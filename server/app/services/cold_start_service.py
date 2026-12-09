"""신규 매장·신메뉴 콜드스타트 대체 수요 (#143).

판매 기록이 짧은 메뉴는 AI 예측이 없거나(skipped_menus) 믿기 어렵다.
그런 메뉴는 최근 판매로 하루 수요를 직접 계산한다.

대상 판정
- 판매 기록이 있는 날짜 수(오늘까지, 판매 수량 > 0)가 COLD_START_MIN_DAYS(14)일 미만인 판매 중 메뉴
- "첫 판매일" 이 아니라 "판매 기록이 있는 날짜 수" 기준이다
  (오래전에 한두 번 팔고 다시 내놓은 메뉴도 기록이 부족하면 대상)

평균 기간: 오늘 이전 FALLBACK_WINDOW_DAYS(14)일 (오늘 − 14 ~ 오늘 − 1). 오늘 판매는 아직 다 안 쌓여서 뺀다
매장 판매일 = 평균 기간 안에서 이 매장에 판매 기록이 있는 날짜 (문 닫은 날·데이터 없는 날은 빼고 나눈다)

대체 수요 (메뉴 1개의 하루 예측 판매량) — 둘 중 하나
1. 자기 평균 (OWN_AVERAGE): 평균 기간에 이 메뉴의 판매가 있으면
   = 이 메뉴의 기간 판매량 ÷ (이 메뉴 첫 판매일부터 어제까지의 매장 판매일 수)
   - 첫 판매일부터 세서, 나온 지 3일 된 메뉴를 14일로 나눠 작게 잡지 않는다
   - 신규 매장에서 아메리카노 100잔·라떼 10잔이면 각각 100·10 으로 (분류 평균으로 섞지 않음)
   - 분류가 없어도 계산한다
2. 분류 평균 (CATEGORY_AVERAGE): 평균 기간에 이 메뉴 판매가 아예 없으면 (신메뉴)
   = 같은 분류(menus.category) 다른 메뉴들의 기간 판매량 합 ÷ (매장 판매일 수 × 그 메뉴 수)
   - 평균 기간에 판매가 있는 같은 분류 메뉴만 쓴다
- 소수 셋째 자리에서 반올림, 초안 기간의 날마다 같은 값을 쓴다

대체 수요를 못 만드는 경우 → 원래대로
- 자기 판매가 없고, 분류가 비어 있거나 같은 분류에 평균 기간 판매가 있는 다른 메뉴가 없음
- 이때 AI 예측이 있으면 그 예측을 쓰고, 없으면 지금처럼 skipped_menus 로 알린다

대상 메뉴에 AI 예측이 있어도 대체 수요를 쓴다 (기록이 짧은 메뉴의 AI 예측은 믿기 어려움).
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.menu import Menu
from app.models.sale import Sale

COLD_START_MIN_DAYS = 14     # 판매 기록이 이보다 적은 날짜 수면 콜드스타트
FALLBACK_WINDOW_DAYS = 14    # 평균을 낼 최근 기간 (일)
QUANTITY_STEP = Decimal("0.001")

OWN_AVERAGE = "OWN_AVERAGE"            # 자기 최근 판매 평균
CATEGORY_AVERAGE = "CATEGORY_AVERAGE"  # 같은 분류 다른 메뉴들의 평균 (자기 판매 없음)


class ColdStartService:
    @staticmethod
    def history_days(db: Session, store_id: int, menu_ids: list[int], until: date) -> dict[int, int]:
        """{menu_id: 판매 기록이 있는 날짜 수} — until 까지(포함), 판매 수량 > 0."""
        if not menu_ids:
            return {}
        rows = (
            db.query(Sale.menu_id, func.count(func.distinct(Sale.sale_date)))
            .filter(
                Sale.store_id == store_id,
                Sale.menu_id.in_(menu_ids),
                Sale.sale_date <= until,
                Sale.quantity > 0,
            )
            .group_by(Sale.menu_id)
            .all()
        )
        return {menu_id: count for menu_id, count in rows}

    @staticmethod
    def apply(
        db: Session, store_id: int, menus: list[Menu], forecasts: dict, today: date, end: date
    ) -> tuple[dict, dict[int, dict]]:
        """콜드스타트 메뉴의 예측을 자기 평균 또는 분류 평균으로 바꾼다.

        forecasts: {menu_id: {날짜: (예측 판매량, is_cold_start, 모델)}} (draft_generation_service 형식)
        반환
        - 바뀐 forecasts (새 dict). 대체 수요는 (하루 평균, True, None) — 모델 없음
        - basis: {menu_id: 기준} — explanation.cold_start_basis 에 넣을 값
        """
        result = dict(forecasts)
        basis: dict[int, dict] = {}
        if not menus:
            return result, basis

        history = ColdStartService.history_days(db, store_id, [m.id for m in menus], today)
        targets = [m for m in menus if history.get(m.id, 0) < COLD_START_MIN_DAYS]
        if not targets:
            return result, basis

        # 평균 기간: 오늘 − 14 ~ 오늘 − 1
        period_from = today - timedelta(days=FALLBACK_WINDOW_DAYS)
        period_to = today - timedelta(days=1)
        in_period = (
            Sale.store_id == store_id,
            Sale.sale_date >= period_from,
            Sale.sale_date <= period_to,
            Sale.quantity > 0,
        )
        store_days = sorted(
            d for (d,) in db.query(Sale.sale_date).filter(*in_period, Sale.menu_id.isnot(None)).distinct().all()
        )
        if not store_days:  # 최근 판매가 하나도 없는 매장
            return result, basis

        # 메뉴별 기간 판매량 · 기간 안 첫 판매일
        period_sales = {
            menu_id: (Decimal(qty), first_day)
            for menu_id, qty, first_day in db.query(Sale.menu_id, func.sum(Sale.quantity), func.min(Sale.sale_date))
            .filter(*in_period, Sale.menu_id.in_([m.id for m in menus]))
            .group_by(Sale.menu_id)
            .all()
        }
        by_category: dict[str, list[Menu]] = defaultdict(list)
        for m in menus:
            if m.category:
                by_category[m.category].append(m)

        days = [today + timedelta(days=i) for i in range((end - today).days + 1)]
        for menu in targets:
            own = period_sales.get(menu.id)
            if own and own[0] > 0:
                # 1. 자기 평균: 첫 판매일부터 어제까지의 매장 판매일로 나눈다
                qty, first_day = own
                used_days = sum(1 for d in store_days if d >= first_day)
                daily = (qty / used_days).quantize(QUANTITY_STEP, rounding=ROUND_HALF_UP)
                entry = {
                    "method": OWN_AVERAGE,
                    "period_from": first_day.isoformat(),
                    "sales_days": used_days,
                    "menu_count": 1,
                }
            else:
                # 2. 분류 평균: 같은 분류 다른 메뉴들
                if not menu.category:
                    continue
                peers = [
                    p for p in by_category[menu.category]
                    if p.id != menu.id and period_sales.get(p.id, (Decimal("0"),))[0] > 0
                ]
                if not peers:
                    continue
                total = sum((period_sales[p.id][0] for p in peers), Decimal("0"))
                daily = (total / (len(store_days) * len(peers))).quantize(QUANTITY_STEP, rounding=ROUND_HALF_UP)
                entry = {
                    "method": CATEGORY_AVERAGE,
                    "period_from": period_from.isoformat(),
                    "sales_days": len(store_days),
                    "menu_count": len(peers),
                }
            if daily <= 0:
                continue
            result[menu.id] = {day: (daily, True, None) for day in days}
            basis[menu.id] = {
                "menu_id": menu.id,
                "menu_name": menu.name,
                "method": entry["method"],
                "category": menu.category,
                "history_days": history.get(menu.id, 0),
                "period_from": entry["period_from"],
                "period_to": period_to.isoformat(),
                "sales_days": entry["sales_days"],
                "menu_count": entry["menu_count"],
                "daily_qty": float(daily),
            }
        return result, basis