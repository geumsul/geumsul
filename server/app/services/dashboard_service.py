from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft
from app.models.sale import Sale
from app.services.alert_service import AlertService
from app.services.inventory_service import InventoryService
from app.services.order_view import draft_views, order_views

# 한국 시간 (서버가 해외 리전이어도 '오늘'·'이번 주'를 한국 기준으로 계산)
KST = timezone(timedelta(hours=9))
LOW_STOCK_ITEMS_LIMIT = 10
WEEKLY_SALES_DAYS = 7


def today_kst() -> date:
    return datetime.now(KST).date()


def kst_start_utc(day: date) -> datetime:
    """그 날짜(한국 시간) 00:00 을 UTC 로. DB 의 timestamptz 와 비교할 때 쓴다."""
    return datetime.combine(day, time.min, tzinfo=KST).astimezone(timezone.utc)


def _orders_amount(db: Session, store_id: int, start_utc: datetime, end_utc: datetime | None = None) -> int | None:
    """기간 안 발주의 금액 합계. 발주가 없으면 0, 발주는 있는데 단가 있는 품목이 하나도 없으면 None."""
    query = db.query(Order).filter(Order.store_id == store_id, Order.created_at >= start_utc)
    if end_utc is not None:
        query = query.filter(Order.created_at < end_utc)
    orders = query.all()
    if not orders:
        return 0

    totals = [o["total_amount"] for o in order_views(db, store_id, orders)]
    known = [t for t in totals if t is not None]
    return sum(known) if known else None


def _change_rate(current: int | None, previous: int | None) -> float | None:
    """지난 기간 대비 % (소수 첫째 자리). 지난 기간이 0 이거나 금액을 모르면 비교 불가 → None."""
    if current is None or not previous:
        return None
    rate = (Decimal(current) - Decimal(previous)) / Decimal(previous) * 100
    return float(rate.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


class DashboardService:
    @staticmethod
    def get_summary(db: Session, store_id: int) -> dict:
        today = today_kst()

        # 이번 주 월요일 00:00 (한국 시간) → DB 비교용으로 UTC 로 변환
        monday = today - timedelta(days=today.weekday())
        week_start_utc = kst_start_utc(monday)

        # 1. 승인 대기 초안 / 입고 대기 발주
        pending_drafts_count = (
            db.query(OrderDraft)
            .filter(OrderDraft.store_id == store_id, OrderDraft.status == "PENDING")
            .count()
        )
        pending_orders_count = (
            db.query(Order)
            .filter(Order.store_id == store_id, Order.status == "ORDERED")
            .count()
        )

        # 2. 이번 주 발주 건수 · 수량
        this_week_order_count = (
            db.query(Order)
            .filter(Order.store_id == store_id, Order.created_at >= week_start_utc)
            .count()
        )
        this_week_order_quantity = (
            db.query(func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, OrderItem.order_id == Order.id)
            .filter(Order.store_id == store_id, Order.created_at >= week_start_utc)
            .scalar()
        )

        # 3. 이번 주 발주액 + 지난주 같은 기간(월~같은 요일) 대비 %
        weekly_order_amount = _orders_amount(db, store_id, week_start_utc)
        last_monday = monday - timedelta(days=7)
        last_week_end = last_monday + timedelta(days=(today - monday).days + 1)  # 지난주 같은 요일 다음 날 00:00
        last_week_amount = _orders_amount(db, store_id, kst_start_utc(last_monday), kst_start_utc(last_week_end))
        weekly_order_change_rate = _change_rate(weekly_order_amount, last_week_amount)

        # 4. 오늘 만들어진 발주 초안 (가장 최근 1개)
        today_draft_model = (
            db.query(OrderDraft)
            .filter(OrderDraft.store_id == store_id, OrderDraft.created_at >= kst_start_utc(today))
            .order_by(OrderDraft.id.desc())
            .first()
        )
        today_draft = None
        if today_draft_model:
            view = draft_views(db, store_id, [today_draft_model])[0]
            today_draft = {
                "id": view["id"],
                "item_count": view["item_count"],
                "amount": view["total_amount"],
                "status": view["status"],
            }

        # 5. 재고 부족 — 재고 API 와 같은 기준 (미입고 품목도 0 으로 포함)
        low_items = InventoryService.get_inventory_status(db, store_id, low_only=True)
        low_items.sort(key=lambda i: i["quantity"] - i["safety_stock"])  # 많이 부족한 순
        top_low_items = low_items[:LOW_STOCK_ITEMS_LIMIT]

        # 6. 매출: 오늘 + 최근 7일 일별 (판매 없는 날은 0)
        first_day = today - timedelta(days=WEEKLY_SALES_DAYS - 1)
        revenue_by_day = {
            sale_date: int(total)
            for sale_date, total in db.query(Sale.sale_date, func.coalesce(func.sum(Sale.revenue), 0))
            .filter(Sale.store_id == store_id, Sale.sale_date >= first_day, Sale.sale_date <= today)
            .group_by(Sale.sale_date)
            .all()
        }
        weekly_sales = [
            {"date": day, "amount": revenue_by_day.get(day, 0)}
            for day in (first_day + timedelta(days=n) for n in range(WEEKLY_SALES_DAYS))
        ]

        return {
            "today": today,
            # ---- 프론트 화면 구조 (#54) ----
            "today_draft": today_draft,
            "shortages": [
                {
                    "item_id": i["product_id"],
                    "name": i["product_name"],
                    "stock": i["quantity"],
                    "safety_stock": i["safety_stock"],
                    "unit": i["unit"],
                }
                for i in top_low_items
            ],
            "weekly_order_amount": weekly_order_amount,
            "weekly_order_change_rate": weekly_order_change_rate,
            "weekly_sales": weekly_sales,
            "weather": None,  # 이번 범위에서 제외 (추후)
            # ---- 기존 필드 ----
            "pending_drafts_count": pending_drafts_count,
            "pending_orders_count": pending_orders_count,
            "this_week_order_count": this_week_order_count,
            "this_week_order_quantity": this_week_order_quantity,  # Decimal 그대로 (int 로 바꾸면 2.5 → 2 로 잘림)
            "this_week_order_amount": weekly_order_amount,
            "low_stock_count": len(low_items),
            "low_stock_items": [
                {
                    "product_id": i["product_id"],
                    "product_name": i["product_name"],
                    "unit": i["unit"],
                    "quantity": i["quantity"],
                    "safety_stock": i["safety_stock"],
                }
                for i in top_low_items
            ],
            "today_sales_revenue": revenue_by_day.get(today, 0),
            "unread_alerts_count": AlertService.count_unread(db, store_id),
        }