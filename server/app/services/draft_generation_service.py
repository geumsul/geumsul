"""예측 기반 발주 초안 생성 (#65).

계산 (품목마다)
    기간           = lead_time + order_cycle_days (일), 오늘(한국 시간)부터
    예측 재료 수요 = Σ (기간 내 메뉴별 predicted_qty × 레시피 1개당 사용량)
    부족분         = max(0, 예측 재료 수요 + 안전재고 − 현재 재고 − 입고 예정)
    추천 수량      = 부족분을 묶음 단위(pack_size)로 올림
                     (pack_size 가 없으면 ea 는 정수로, g·ml 은 소수 셋째 자리로 올림)

입력
- forecasts: 활성 모델 버전(model_versions.is_active)의 결과만
  - 설정 DRAFT_MODEL_NAME 모델의 예측이 이 매장·기간에 있으면 그 모델 예측만 쓴다 (#117)
  - 없으면 활성 버전 전체에서 같은 메뉴·날짜는 모델 버전 id 가 큰 것을 쓴다
- menus / menu_recipes: 판매 중인 메뉴, 삭제 안 된 품목만
- inventory: 현재 재고
- 입고 예정: ORDERED 발주의 order_items 수량 합 (부분 입고는 MVP 제외)

초안
- 매장당 대기(PENDING) 초안은 1개 (#79, DB 부분 유니크 인덱스로 보장)
  - 오늘 만들어진 PENDING 초안이 있으면 새로 만들지 않고 갱신한다
    (같은 품목은 추천값·근거를 갱신, 필요 없어진 품목은 삭제)
  - 이전 날짜의 PENDING 초안은 만료(EXPIRED) 처리한다 (부족한 재료가 없어 새 초안을 안 만들 때도)
  - 동시에 두 요청이 새 초안을 만들려 하면 하나는 인덱스에 걸리고, 다시 시도해서 먼저 만든 초안을 갱신한다
- 사장님이 고친 수량 (#78, PM 결정 A안)
  - 새 추천 수량이 고칠 때의 추천 수량(adjusted_base_quantity)과 같으면 수정값을 유지
  - 다르면 수정값을 초기화해서 새 추천 수량으로 발주되게 한다
    → previous_adjusted_quantity 에 초기화된 값을 남기고(화면 알림용), 이력에 REGENERATE_RESET 로 기록
- 부족분이 0 인 품목은 넣지 않는다
- 예측이 없는 메뉴는 건너뛰고 응답의 skipped_menus 로 알려 준다
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.enums import PRODUCT_UNIT_LABELS, DraftItemLogChangeType, ProductUnit
from app.models.forecast import Forecast, ModelVersion
from app.models.inventory import Inventory
from app.models.menu import Menu
from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.order_draft_item_log import OrderDraftItemLog
from app.models.product import Product
from app.schemas.common import format_quantity
from app.services.dashboard_service import kst_start_utc, today_kst
from app.services.order_draft_service import OrderDraftService
from app.services.order_view import draft_views

QUANTITY_STEP = Decimal("0.001")
TOP_MENU_FACTORS = 3  # explanation 에 메뉴별 기여를 몇 개까지 보여줄지


def round_up_order_quantity(shortage: Decimal, pack_size: Decimal | None, unit: ProductUnit | None) -> Decimal:
    """부족분을 주문 가능한 수량으로 올린다."""
    if pack_size:
        pack = Decimal(pack_size)
        return (shortage / pack).to_integral_value(rounding=ROUND_CEILING) * pack
    if unit == ProductUnit.EA:
        return shortage.to_integral_value(rounding=ROUND_CEILING)
    return shortage.quantize(QUANTITY_STEP, rounding=ROUND_CEILING)


def _unit_label(product: Product) -> str:
    return PRODUCT_UNIT_LABELS.get(product.unit, "") if product.unit else ""


def _period_days(product: Product) -> int:
    return max(1, (product.lead_time or 0) + (product.order_cycle_days or 1))


def _model_info(models: set[tuple[str, str, str]]) -> dict | None:
    """품목 계산에 쓴 예측 모델 (#119). 모델이 1개면 {name, version, algorithm}, 없거나 섞였으면 None."""
    if len(models) != 1:
        return None
    name, version, algorithm = next(iter(models))
    return {"name": name, "version": version, "algorithm": algorithm}


class DraftGenerationService:
    @staticmethod
    def _load_forecasts(db: Session, store_id: int, menu_ids: list[int], start: date, end: date) -> dict:
        """{menu_id: {target_date: (predicted_qty, is_cold_start, 모델)}} — 활성 모델 버전만.

        DRAFT_MODEL_NAME 모델의 예측이 있으면 그것만 쓴다 (#117).
        없으면 활성 버전 전체에서, 같은 메뉴·날짜가 겹치면 모델 버전 id 가 큰 것을 쓴다.
        모델 = (name, version, algorithm). 초안에 실제로 쓴 모델을 남기는 데 쓴다 (#119).
        """
        if not menu_ids:
            return {}
        query = (
            db.query(Forecast, ModelVersion.name, ModelVersion.version, ModelVersion.algorithm)
            .join(ModelVersion, Forecast.model_version_id == ModelVersion.id)
            .filter(
                Forecast.store_id == store_id,
                Forecast.menu_id.in_(menu_ids),
                Forecast.target_date >= start,
                Forecast.target_date <= end,
                ModelVersion.is_active.is_(True),
            )
            .order_by(Forecast.model_version_id)
        )
        rows = query.filter(ModelVersion.name == settings.DRAFT_MODEL_NAME).all() or query.all()
        result: dict[int, dict[date, tuple[Decimal, bool, tuple[str, str, str]]]] = defaultdict(dict)
        for row, name, version, algorithm in rows:  # model_version_id 오름차순이라 뒤에 온 값이 덮어씀
            result[row.menu_id][row.target_date] = (
                Decimal(row.predicted_qty), bool(row.is_cold_start), (name, version, algorithm)
            )
        return result

    @staticmethod
    def calculate(db: Session, store_id: int, today: date) -> tuple[list[dict], list[dict]]:
        """(초안에 넣을 품목 목록, 예측 없어서 건너뛴 메뉴 목록) 을 계산한다. DB 는 바꾸지 않는다."""
        products = {
            p.id: p
            for p in db.query(Product).filter(Product.store_id == store_id, Product.is_active.is_(True)).all()
        }
        menus = (
            db.query(Menu)
            .options(selectinload(Menu.recipe))
            .filter(Menu.store_id == store_id, Menu.is_active.is_(True))
            .order_by(Menu.id)
            .all()
        )

        # 1. 예측 조회 기간: 오늘 ~ (가장 긴 품목 기간)
        longest = max((_period_days(p) for p in products.values()), default=1)
        end = today + timedelta(days=longest - 1)
        forecasts = DraftGenerationService._load_forecasts(db, store_id, [m.id for m in menus], today, end)
        skipped_menus = [{"menu_id": m.id, "menu_name": m.name} for m in menus if not forecasts.get(m.id)]

        # 2. 품목별 예측 재료 수요 (+ 메뉴별 기여, 콜드 스타트 여부)
        demand: dict[int, Decimal] = defaultdict(Decimal)
        contributions: dict[int, list[tuple[str, Decimal, Decimal]]] = defaultdict(list)  # (메뉴명, 예측 판매량, 재료량)
        cold_start: set[int] = set()
        used_models: dict[int, set[tuple[str, str, str]]] = defaultdict(set)  # 품목별 실제로 쓴 모델 (#119)
        for menu in menus:
            menu_forecast = forecasts.get(menu.id)
            if not menu_forecast:
                continue
            for recipe in menu.recipe:
                product = products.get(recipe.product_id)
                if product is None:  # 삭제된 품목
                    continue
                last_day = today + timedelta(days=_period_days(product) - 1)
                in_period = [(qty, cold, model) for day, (qty, cold, model) in menu_forecast.items() if day <= last_day]
                if not in_period:
                    continue
                menu_qty = sum((qty for qty, _, _ in in_period), Decimal("0"))
                amount = menu_qty * Decimal(recipe.quantity)
                demand[product.id] += amount
                contributions[product.id].append((menu.name, menu_qty, amount))
                if any(cold for _, cold, _ in in_period):
                    cold_start.add(product.id)
                used_models[product.id].update(model for _, _, model in in_period)

        # 3. 현재 재고 · 입고 예정
        current = {
            pid: Decimal(qty)
            for pid, qty in db.query(Inventory.product_id, func.coalesce(func.sum(Inventory.quantity), 0))
            .filter(Inventory.store_id == store_id)
            .group_by(Inventory.product_id)
            .all()
        }
        incoming = {
            pid: Decimal(qty)
            for pid, qty in db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, OrderItem.order_id == Order.id)
            .filter(Order.store_id == store_id, Order.status == "ORDERED")
            .group_by(OrderItem.product_id)
            .all()
        }

        # 4. 부족분 → 추천 수량
        items = []
        for pid, product in sorted(products.items()):
            forecast_qty = demand.get(pid, Decimal("0")).quantize(QUANTITY_STEP, rounding=ROUND_CEILING)
            safety = Decimal(product.safety_stock or 0)
            stock = current.get(pid, Decimal("0"))
            coming = incoming.get(pid, Decimal("0"))
            shortage = forecast_qty + safety - stock - coming
            if shortage <= 0:
                continue
            suggested = round_up_order_quantity(shortage, product.pack_size, product.unit)

            unit = _unit_label(product)
            factors = []
            ranked = sorted(contributions.get(pid, []), key=lambda c: c[2], reverse=True)
            for name, menu_qty, amount in ranked[:TOP_MENU_FACTORS]:
                factors.append({
                    "feature": f"menu:{name}",
                    "label": f"{name} 예측 {format_quantity(menu_qty)}개 ({_period_days(product)}일)",
                    "effect": float(amount),
                })
            rest = ranked[TOP_MENU_FACTORS:]
            if rest:
                factors.append({
                    "feature": "menu:others",
                    "label": f"그 밖의 메뉴 {len(rest)}개",
                    "effect": float(sum((a for _, _, a in rest), Decimal("0"))),
                })
            factors.append({"feature": "safety_stock", "label": f"안전재고 {format_quantity(safety)}{unit}", "effect": float(safety)})
            factors.append({"feature": "current_stock", "label": f"현재 재고 {format_quantity(stock)}{unit}", "effect": -float(stock)})
            if coming:
                factors.append({"feature": "incoming", "label": f"입고 예정 {format_quantity(coming)}{unit}", "effect": -float(coming)})
            if suggested > shortage:
                pack_text = f"묶음 단위({format_quantity(product.pack_size)}{unit})" if product.pack_size else "주문 단위"
                factors.append({"feature": "rounding", "label": f"{pack_text}로 올림", "effect": float(suggested - shortage)})

            items.append({
                "product_id": pid,
                "suggested_quantity": suggested,
                "forecast_qty": forecast_qty,
                "current_stock": stock,
                "incoming_qty": coming,
                "safety_stock": safety,
                "explanation": {
                    "factors": factors,
                    "cold_start": pid in cold_start,
                    "model": _model_info(used_models.get(pid, set())),
                },
            })
        return items, skipped_menus

    @staticmethod
    def generate(db: Session, store_id: int, today: date | None = None) -> dict:
        """초안 생성 또는 오늘 PENDING 초안 갱신. 응답용 dict 를 돌려준다."""
        today = today or today_kst()
        try:
            return DraftGenerationService._generate(db, store_id, today)
        except IntegrityError:
            # 동시에 들어온 다른 요청이 먼저 PENDING 초안을 만들었다 (매장당 1개 인덱스, #79).
            # 다시 계산하면 그 초안을 "오늘 초안"으로 찾아서 갱신한다.
            db.rollback()
            return DraftGenerationService._generate(db, store_id, today)

    @staticmethod
    def _generate(db: Session, store_id: int, today: date) -> dict:
        items, skipped_menus = DraftGenerationService.calculate(db, store_id, today)
        today_start = kst_start_utc(today)

        draft = (
            db.query(OrderDraft)
            .filter(
                OrderDraft.store_id == store_id,
                OrderDraft.status == "PENDING",
                OrderDraft.created_at >= today_start,
            )
            .order_by(OrderDraft.id.desc())
            .with_for_update()
            .first()
        )

        if draft is None and not items:
            try:
                expired_ids = OrderDraftService.expire_pending_drafts(db, store_id, before=today_start)
                db.commit()
            except Exception:
                db.rollback()
                raise
            message = "부족한 재료가 없어 초안을 만들지 않았습니다."
            if expired_ids:
                message += f" 이전 날짜 대기 초안 {len(expired_ids)}개를 만료 처리했습니다."
            return {
                "message": message,
                "created": False,
                "draft": None,
                "skipped_menus": skipped_menus,
                "reset_item_ids": [],
                "expired_draft_ids": expired_ids,
            }

        created = draft is None
        reset_items: list[OrderDraftItem] = []
        expired_ids: list[int] = []
        try:
            # 이전 날짜 대기 초안은 만료 (새 PENDING 을 넣기 전에 해야 인덱스에 안 걸림)
            expired_ids = OrderDraftService.expire_pending_drafts(db, store_id, before=today_start)
            if created:
                draft = OrderDraft(store_id=store_id, status="PENDING")
                db.add(draft)
                db.flush()

            existing = {item.product_id: item for item in draft.items}
            new_ids = {data["product_id"] for data in items}

            for data in items:
                item = existing.get(data["product_id"])
                if item is None:
                    draft.items.append(OrderDraftItem(**data))
                else:
                    if DraftGenerationService._reset_stale_adjustment(db, store_id, draft, item, data["suggested_quantity"]):
                        reset_items.append(item)
                    for key, value in data.items():  # 추천값·근거 갱신
                        setattr(item, key, value)

            for product_id, item in existing.items():
                if product_id not in new_ids:  # 더 이상 부족하지 않은 품목
                    draft.items.remove(item)

            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(draft)

        if created:
            message = f"발주 초안을 만들었습니다. (품목 {len(items)}개)"
        elif items:
            message = f"오늘 대기 중인 초안을 갱신했습니다. (품목 {len(items)}개)"
        else:
            message = "부족한 재료가 없어 오늘 대기 중인 초안을 비웠습니다."
        if reset_items:
            message += f" 추천 수량이 바뀌어 수정한 수량을 초기화한 품목이 {len(reset_items)}개 있습니다."
        if expired_ids:
            message += f" 이전 날짜 대기 초안 {len(expired_ids)}개를 만료 처리했습니다."
        return {
            "message": message,
            "created": created,
            "draft": draft_views(db, store_id, [draft])[0],
            "skipped_menus": skipped_menus,
            "reset_item_ids": sorted(item.id for item in reset_items),
            "expired_draft_ids": expired_ids,
        }

    @staticmethod
    def _reset_stale_adjustment(
        db: Session, store_id: int, draft: OrderDraft, item: OrderDraftItem, new_suggested: Decimal
    ) -> bool:
        """사장님 수정값이 새 추천 수량 기준으로 오래됐으면 초기화하고 True (#78).

        고칠 때의 추천 수량(adjusted_base_quantity)이 없는 예전 데이터는 지금 추천 수량을 기준으로 본다.
        """
        if item.adjusted_quantity is None:
            return False
        base = item.adjusted_base_quantity if item.adjusted_base_quantity is not None else item.suggested_quantity
        if Decimal(base) == Decimal(new_suggested):
            return False

        db.add(OrderDraftItemLog(
            store_id=store_id,
            draft_id=draft.id,
            item_id=item.id,
            product_id=item.product_id,
            suggested_quantity=new_suggested,
            before_quantity=item.adjusted_quantity,
            after_quantity=new_suggested,
            changed_by=None,  # 서버가 바꿈
            change_type=DraftItemLogChangeType.REGENERATE_RESET,
        ))
        item.previous_adjusted_quantity = item.adjusted_quantity
        item.adjusted_quantity = None
        item.adjusted_base_quantity = None
        return True