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
- store_events: 사장님이 입력한 매장 일정 (#141) → 메뉴별·날짜별 예측에 반영 (apply_store_events)

콜드스타트 (#143, 자세한 규칙은 cold_start_service)
- 판매 기록이 있는 날짜 수가 14일 미만인 메뉴는 AI 예측 대신 최근 14일 판매로 하루 수요를 계산한다
  - 자기 판매가 있으면 자기 평균 (OWN_AVERAGE)
  - 자기 판매가 아예 없는 신메뉴만 같은 분류 다른 메뉴들의 평균 (CATEGORY_AVERAGE)
- 둘 다 못 하면 원래대로 (AI 예측, 없으면 skipped_menus)
- 대체 수요를 쓴 메뉴가 들어간 품목은 explanation.cold_start = true,
  explanation.cold_start_basis 에 메뉴별 기준(방식, 분류, 평균 기간, 판매일 수, 평균에 쓴 메뉴 수, 하루 평균)
- 메뉴 요인 label 에 "최근 판매 평균" 또는 "○○ 분류 평균" 을 붙인다
- explanation.model 은 AI 예측을 쓴 메뉴의 모델만 본다 (대체 수요는 모델 없음)
- 일정(#141)은 대체 수요에도 똑같이 반영된다

매장 일정 반영 (#141)
- 적용 순서: 휴무 → 행사 배율 → 단체 주문
  1. 휴무(CLOSED): 그 날짜 모든 메뉴 예측 0. 휴무인 날의 행사·단체 주문은 무시하고
     응답 warnings 에 EVENT_ON_CLOSED_DAY 경고를 넣는다 (사장님이 날짜를 잘못 넣었을 수 있음)
  2. 행사(EVENT): 그 날짜·분류 메뉴 예측 × 배율. 같은 날·분류에 행사가 여러 개면 배율을 곱한다
  3. 단체 주문(GROUP_ORDER): 그 날짜·분류에 +수량. 같은 날·분류에 여러 개면 수량을 더한다
     - 분류 안 메뉴들에 그날 예측(행사 반영 후) 비율대로 나눈다
     - 그 분류 메뉴들의 그날 예측이 모두 없거나 0 이면 판매 중인 메뉴들에 똑같이 나눈다
- 품목의 forecast_qty(예측 재료 수요)는 일정 반영 후 값
- explanation: 메뉴별 요인(menu:*)은 원래 예측 그대로 두고, 일정으로 바뀐 양은 일정마다
  event:GROUP_ORDER / event:EVENT / event:CLOSED 요인으로 따로 넣는다
  (event_type, event_date, category, menu_qty = 일정으로 더해지거나 빠진 메뉴 개수, effect = 재료량)
- 등록했지만 이번 초안에 반영되지 않은 일정은 warnings 에 EVENT_NOT_APPLIED 경고를 넣는다
  - NO_MENU: 그 분류에 판매 중인 메뉴가 없음 (등록 후 메뉴를 삭제함) — 일정마다 1건
  - NO_FORECAST: 행사인데 그날 그 분류 메뉴의 AI 예측이 없거나 0 (배율을 곱할 값이 없음) — 일정마다 1건
    (단체 주문은 예측이 없어도 똑같이 나눠서 반영하므로 해당 없음)
  - OUT_OF_PERIOD: 이번 초안 예측 기간(오늘 ~ 가장 긴 품목 기간) 뒤의 일정 — 모아서 1건, 다음 초안부터 반영됨
  - 휴무일과 겹친 일정은 EVENT_ON_CLOSED_DAY 로만 알린다 (중복 경고 안 함)
- skipped_menus 는 "AI 예측이 없는 메뉴" 그대로 (단체 주문으로만 수요가 생긴 메뉴도 포함될 수 있음)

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
from app.models.enums import PRODUCT_UNIT_LABELS, DraftItemLogChangeType, ProductUnit, StoreEventType
from app.models.forecast import Forecast, ModelVersion
from app.models.inventory import Inventory
from app.models.menu import Menu
from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.order_draft_item_log import OrderDraftItemLog
from app.models.product import Product
from app.models.store_event import StoreEvent
from app.schemas.common import format_quantity
from app.services.cold_start_service import OWN_AVERAGE, ColdStartService
from app.services.dashboard_service import kst_start_utc, today_kst
from app.services.order_draft_service import OrderDraftService
from app.services.order_view import draft_views
from app.services.store_event_service import StoreEventService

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


EVENT_ORDER = {StoreEventType.CLOSED: 0, StoreEventType.EVENT: 1, StoreEventType.GROUP_ORDER: 2}


def apply_store_events(
    menus: list[Menu], forecasts: dict, events: list[StoreEvent]
) -> tuple[dict[int, dict[date, Decimal]], dict[int, list[tuple[date, tuple, Decimal]]]]:
    """메뉴별·날짜별 예측에 매장 일정을 반영한다 (#141). 순서: 휴무 → 행사 배율 → 단체 주문.

    반환
    - daily:  {menu_id: {날짜: 일정 반영 후 예측 판매량}}
    - deltas: {menu_id: [(날짜, 일정 키, 일정으로 바뀐 판매량)]}
      일정 키 = (유형, 날짜, 분류, 배율 또는 단체 주문 총수량) — 품목 explanation 에서 일정별로 묶는 데 쓴다
    """
    daily: dict[int, dict[date, Decimal]] = {
        m.id: {day: qty for day, (qty, _, _) in forecasts.get(m.id, {}).items()} for m in menus
    }
    deltas: dict[int, list[tuple[date, tuple, Decimal]]] = defaultdict(list)
    by_category: dict[str, list[Menu]] = defaultdict(list)
    for m in menus:
        if m.category:
            by_category[m.category].append(m)

    # 1. 휴무: 그날 모든 메뉴 0
    closed = sorted({e.event_date for e in events if e.event_type == StoreEventType.CLOSED})
    for day in closed:
        key = (StoreEventType.CLOSED, day, None, None)
        for m in menus:
            qty = daily[m.id].get(day)
            if qty:
                deltas[m.id].append((day, key, -qty))
                daily[m.id][day] = Decimal("0")
    closed_days = set(closed)

    # 2. 행사: 같은 날·분류 배율은 곱한다
    multipliers: dict[tuple[date, str], Decimal] = defaultdict(lambda: Decimal("1"))
    for e in events:
        if e.event_type == StoreEventType.EVENT and e.event_date not in closed_days:
            multipliers[(e.event_date, e.category)] *= Decimal(e.multiplier)
    for (day, category), rate in sorted(multipliers.items()):
        key = (StoreEventType.EVENT, day, category, rate)
        for m in by_category.get(category, []):
            qty = daily[m.id].get(day)
            if qty:
                delta = qty * (rate - 1)
                if delta:
                    deltas[m.id].append((day, key, delta))
                    daily[m.id][day] = qty + delta

    # 3. 단체 주문: 같은 날·분류 수량은 더하고, 분류 안 메뉴에 예측 비율대로 (예측이 없으면 똑같이) 나눈다
    group_orders: dict[tuple[date, str], Decimal] = defaultdict(Decimal)
    for e in events:
        if e.event_type == StoreEventType.GROUP_ORDER and e.event_date not in closed_days:
            group_orders[(e.event_date, e.category)] += Decimal(e.quantity)
    for (day, category), total in sorted(group_orders.items()):
        members = by_category.get(category, [])
        if not members:  # 그 분류 메뉴가 모두 삭제됨 → 반영할 곳 없음
            continue
        key = (StoreEventType.GROUP_ORDER, day, category, total)
        weights = {m.id: daily[m.id].get(day, Decimal("0")) for m in members}
        weight_sum = sum(weights.values(), Decimal("0"))
        for m in members:
            share = total * weights[m.id] / weight_sum if weight_sum > 0 else total / len(members)
            if share:
                deltas[m.id].append((day, key, share))
                daily[m.id][day] = daily[m.id].get(day, Decimal("0")) + share
    return daily, deltas


def closed_day_warnings(events: list[StoreEvent]) -> list[dict]:
    """휴무일에 단체 주문·행사가 같이 등록돼 있으면 경고 (#141). 계산은 휴무(0)로 한다."""
    closed: dict[date, list[int]] = defaultdict(list)
    for e in events:
        if e.event_type == StoreEventType.CLOSED:
            closed[e.event_date].append(e.id)
    ignored: dict[date, list[StoreEvent]] = defaultdict(list)
    for e in events:
        if e.event_type != StoreEventType.CLOSED and e.event_date in closed:
            ignored[e.event_date].append(e)

    warnings = []
    for day in sorted(ignored):
        group = sum(1 for e in ignored[day] if e.event_type == StoreEventType.GROUP_ORDER)
        event = sum(1 for e in ignored[day] if e.event_type == StoreEventType.EVENT)
        parts = ([f"단체 주문 {group}건"] if group else []) + ([f"행사 {event}건"] if event else [])
        warnings.append({
            "code": "EVENT_ON_CLOSED_DAY",
            "message": (
                f"{day.month}/{day.day} 휴무일에 {'·'.join(parts)}이 함께 등록돼 있어 "
                "휴무(판매 0)로 계산했습니다. 날짜를 확인해 주세요."
            ),
            "event_date": day.isoformat(),
            "event_ids": sorted(closed[day] + [e.id for e in ignored[day]]),
        })
    return warnings


def _event_text(e: StoreEvent) -> str:
    """경고 문장용 일정 이름. 예) 12/10 행사 ×1.5 (커피)"""
    when = f"{e.event_date.month}/{e.event_date.day}"
    if e.event_type == StoreEventType.EVENT:
        return f"{when} 행사 ×{format_quantity(e.multiplier)} ({e.category})"
    return f"{when} 단체 주문 {format_quantity(e.quantity)}개 ({e.category})"


def not_applied_warnings(
    menus: list[Menu], forecasts: dict, events: list[StoreEvent], later_events: list[StoreEvent],
    today: date, end: date,
) -> list[dict]:
    """등록했지만 이번 초안에 반영되지 않은 일정 → EVENT_NOT_APPLIED 경고.

    events: 이번 초안 기간(today ~ end) 일정 / later_events: end 뒤 일정
    """
    closed_days = {e.event_date for e in events if e.event_type == StoreEventType.CLOSED}
    by_category: dict[str, list[Menu]] = defaultdict(list)
    for m in menus:
        if m.category:
            by_category[m.category].append(m)

    warnings = []
    for e in events:
        if e.event_type == StoreEventType.CLOSED or e.event_date in closed_days:
            continue  # 휴무 겹침은 EVENT_ON_CLOSED_DAY 경고로 알림
        members = by_category.get(e.category, [])
        if not members:
            reason = "NO_MENU"
            detail = f"판매 중인 '{e.category}' 메뉴가 없어"
        elif e.event_type == StoreEventType.EVENT and not any(
            forecasts.get(m.id, {}).get(e.event_date, (Decimal("0"),))[0] for m in members
        ):
            reason = "NO_FORECAST"
            detail = f"그날 '{e.category}' 메뉴의 AI 예측이 없어"
        else:
            continue
        warnings.append({
            "code": "EVENT_NOT_APPLIED",
            "reason": reason,
            "message": f"{detail} {_event_text(e)} 일정이 이번 초안에 반영되지 않았습니다.",
            "event_date": e.event_date.isoformat(),
            "event_ids": [e.id],
        })

    later = [e for e in later_events if e.event_type != StoreEventType.CLOSED]
    if later:
        warnings.append({
            "code": "EVENT_NOT_APPLIED",
            "reason": "OUT_OF_PERIOD",
            "message": (
                f"이번 초안 기간({today.month}/{today.day}~{end.month}/{end.day}) 뒤의 일정 {len(later)}건은 "
                "아직 반영되지 않았습니다. 날짜가 가까워지면 다음 초안에 반영됩니다."
            ),
            "event_date": None,
            "event_ids": [e.id for e in later],
        })
    return warnings


def _event_factor(key: tuple, menu_qty: Decimal, amount: Decimal) -> dict:
    """일정 하나가 품목 수요에 준 영향 → explanation 요인 (#141)."""
    event_type, day, category, value = key
    menu_qty = menu_qty.quantize(QUANTITY_STEP)  # 똑같이 나눈 단체 주문(10 ÷ 3 등)도 소수 셋째 자리까지
    when = f"{day.month}/{day.day}"
    sign = "+" if menu_qty >= 0 else "−"
    change = f"{sign}{format_quantity(abs(menu_qty))}개"
    if event_type == StoreEventType.CLOSED:
        label = f"{when} 휴무 (예측 {format_quantity(abs(menu_qty))}개 제외)"
    elif event_type == StoreEventType.EVENT:
        label = f"{when} 행사 ×{format_quantity(value)} ({category}) {change}"
    else:
        label = f"{when} 단체 주문 {format_quantity(value)}개 ({category}) 중 {change} 반영"
    return {
        "feature": f"event:{event_type.value}",
        "label": label,
        "effect": float(amount),
        "event_type": event_type.value,
        "event_date": day.isoformat(),
        "category": category,
        "menu_qty": float(menu_qty),
    }


def _fallback_source(basis: dict | None) -> str | None:
    """콜드스타트 메뉴 요인 label 에 붙일 출처 (#143). 대체 수요를 안 썼으면 None."""
    if not basis:
        return None
    if basis["method"] == OWN_AVERAGE:
        return "최근 판매 평균"
    return f"{basis['category']} 분류 평균"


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
    def calculate(db: Session, store_id: int, today: date) -> tuple[list[dict], list[dict], list[dict]]:
        """(초안에 넣을 품목 목록, 예측 없어서 건너뛴 메뉴 목록, 경고 목록) 을 계산한다. DB 는 바꾸지 않는다."""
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
        # 1-0. 콜드스타트 (#143): 판매 기록 14일 미만 메뉴는 자기 평균, 판매가 없으면 같은 분류 평균으로
        forecasts, cold_basis = ColdStartService.apply(db, store_id, menus, forecasts, today, end)
        skipped_menus = [{"menu_id": m.id, "menu_name": m.name} for m in menus if not forecasts.get(m.id)]

        # 1-1. 매장 일정 반영 (#141): 휴무 → 행사 배율 → 단체 주문
        events = StoreEventService.get_events_in_period(db, store_id, today, end)
        daily, event_deltas = apply_store_events(menus, forecasts, events)
        later_events = StoreEventService.get_events(db, store_id, end + timedelta(days=1), None)
        warnings = closed_day_warnings(events) + not_applied_warnings(
            menus, forecasts, events, later_events, today, end
        )

        # 2. 품목별 예측 재료 수요 (+ 메뉴별 기여, 콜드 스타트 여부)
        demand: dict[int, Decimal] = defaultdict(Decimal)
        # (메뉴명, 예측 판매량, 재료량, 대체 수요를 썼으면 label 에 붙일 출처)
        contributions: dict[int, list[tuple[str, Decimal, Decimal, str | None]]] = defaultdict(list)
        cold_start: set[int] = set()
        cold_start_basis: dict[int, list[dict]] = defaultdict(list)  # 품목별 콜드스타트 기준 (#143)
        used_models: dict[int, set[tuple[str, str, str]]] = defaultdict(set)  # 품목별 실제로 쓴 모델 (#119)
        # 품목별 일정 영향 {일정 키: [메뉴 개수 변화, 재료량 변화]} (#141)
        event_effects: dict[int, dict[tuple, list[Decimal]]] = defaultdict(dict)
        for menu in menus:
            menu_daily = daily.get(menu.id)
            if not menu_daily:
                continue
            base = forecasts.get(menu.id, {})  # 원래 AI 예측 (일정 반영 전)
            for recipe in menu.recipe:
                product = products.get(recipe.product_id)
                if product is None:  # 삭제된 품목
                    continue
                per_unit = Decimal(recipe.quantity)
                last_day = today + timedelta(days=_period_days(product) - 1)
                days = [day for day in menu_daily if day <= last_day]
                if not days:
                    continue
                # 수요는 일정 반영 후 값
                demand[product.id] += sum((menu_daily[day] for day in days), Decimal("0")) * per_unit
                # explanation 의 메뉴 요인은 원래 예측
                base_days = [day for day in days if day in base]
                if base_days:
                    base_qty = sum((base[day][0] for day in base_days), Decimal("0"))
                    fallback = cold_basis.get(menu.id)
                    contributions[product.id].append(
                        (menu.name, base_qty, base_qty * per_unit, _fallback_source(fallback))
                    )
                    if any(base[day][1] for day in base_days):
                        cold_start.add(product.id)
                    if fallback:
                        cold_start_basis[product.id].append(fallback)
                    # 대체 수요(모델 None)는 빼고 AI 예측 모델만
                    used_models[product.id].update(base[day][2] for day in base_days if base[day][2])
                # 일정으로 바뀐 양은 일정별로 모은다
                for day, key, delta in event_deltas.get(menu.id, []):
                    if day <= last_day:
                        effect = event_effects[product.id].setdefault(key, [Decimal("0"), Decimal("0")])
                        effect[0] += delta
                        effect[1] += delta * per_unit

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
            for name, menu_qty, amount, fallback_source in ranked[:TOP_MENU_FACTORS]:
                source = f", {fallback_source}" if fallback_source else ""
                factors.append({
                    "feature": f"menu:{name}",
                    "label": f"{name} 예측 {format_quantity(menu_qty)}개 ({_period_days(product)}일{source})",
                    "effect": float(amount),
                })
            rest = ranked[TOP_MENU_FACTORS:]
            if rest:
                factors.append({
                    "feature": "menu:others",
                    "label": f"그 밖의 메뉴 {len(rest)}개",
                    "effect": float(sum((c[2] for c in rest), Decimal("0"))),
                })
            for key in sorted(event_effects.get(pid, {}), key=lambda k: (k[1], EVENT_ORDER[k[0]], k[2] or "")):
                menu_qty, amount = event_effects[pid][key]
                factors.append(_event_factor(key, menu_qty, amount))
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
                    "cold_start_basis": cold_start_basis.get(pid, []),
                    "model": _model_info(used_models.get(pid, set())),
                },
            })
        return items, skipped_menus, warnings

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
        items, skipped_menus, warnings = DraftGenerationService.calculate(db, store_id, today)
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
            if warnings:
                message += f" 확인이 필요한 일정이 {len(warnings)}건 있습니다."
            return {
                "message": message,
                "created": False,
                "draft": None,
                "skipped_menus": skipped_menus,
                "reset_item_ids": [],
                "expired_draft_ids": expired_ids,
                "warnings": warnings,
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
        if warnings:
            message += f" 확인이 필요한 일정이 {len(warnings)}건 있습니다."
        return {
            "message": message,
            "created": created,
            "draft": draft_views(db, store_id, [draft])[0],
            "skipped_menus": skipped_menus,
            "reset_item_ids": sorted(item.id for item in reset_items),
            "expired_draft_ids": expired_ids,
            "warnings": warnings,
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