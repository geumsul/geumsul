from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft
from app.models.sale import Sale
from app.services.alert_service import AlertService
from app.services.inventory_service import InventoryService

# 한국 시간 (서버가 해외 리전이어도 '오늘'·'이번 주'를 한국 기준으로 계산)
KST = timezone(timedelta(hours=9))
LOW_STOCK_ITEMS_LIMIT = 10


def today_kst() -> date:
    return datetime.now(KST).date()


class DashboardService:
    @staticmethod
    def get_summary(db: Session, store_id: int) -> dict:
        today = today_kst()

        # 이번 주 월요일 00:00 (한국 시간) → DB 비교용으로 UTC 로 변환
        monday = today - timedelta(days=today.weekday())
        week_start_utc = datetime.combine(monday, time.min, tzinfo=KST).astimezone(timezone.utc)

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

        # 3. 재고 부족 — 재고 API 와 같은 기준 (미입고 품목도 0 으로 포함)
        low_items = InventoryService.get_inventory_status(db, store_id, low_only=True)
        low_items.sort(key=lambda i: i["quantity"] - i["safety_stock"])  # 많이 부족한 순

        # 4. 오늘 매출
        today_sales_revenue = (
            db.query(func.coalesce(func.sum(Sale.revenue), 0))
            .filter(Sale.store_id == store_id, Sale.sale_date == today)
            .scalar()
        )

        return {
            "today": today,
            "pending_drafts_count": pending_drafts_count,
            "pending_orders_count": pending_orders_count,
            "this_week_order_count": this_week_order_count,
            "this_week_order_quantity": this_week_order_quantity,  # Decimal 그대로 (int 로 바꾸면 2.5 → 2 로 잘림)
            "this_week_order_amount": None,  # TODO: 단가 필드 확정 후 계산
            "low_stock_count": len(low_items),
            "low_stock_items": [
                {
                    "product_id": i["product_id"],
                    "product_name": i["product_name"],
                    "unit": i["unit"],
                    "quantity": i["quantity"],
                    "safety_stock": i["safety_stock"],
                }
                for i in low_items[:LOW_STOCK_ITEMS_LIMIT]
            ],
            "today_sales_revenue": int(today_sales_revenue),
            "unread_alerts_count": AlertService.count_unread(db, store_id),
        }