from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date
from app.models.order_draft import OrderDraft
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.sale import Sale
from app.models.order import Order

class DashboardService:
    @staticmethod
    def get_summary(db: Session, store_id: int):
        # 1. 승인 대기 중인 AI 초안 건수
        pending_drafts_count = db.query(OrderDraft).filter(
            OrderDraft.store_id == store_id,
            OrderDraft.status == "PENDING"
        ).count()

        # 2. 안전재고 미달 품목 건수 (Inventory와 Product 조인)
        low_stock_count = db.query(Inventory).join(Product, Inventory.product_id == Product.id).filter(
            Inventory.store_id == store_id,
            Inventory.quantity <= Product.safety_stock
        ).count()

        # 3. 오늘 기준 매출액 합계 (없으면 0 반환)
        today = date.today()
        today_sales = db.query(func.sum(Sale.revenue)).filter(
            Sale.store_id == store_id,
            Sale.sale_date == today
        ).scalar()
        today_sales_revenue = today_sales if today_sales else 0

        # 4. 입고 대기(발주 중) 건수
        pending_orders_count = db.query(Order).filter(
            Order.store_id == store_id,
            Order.status == "ORDERED"
        ).count()

        return {
            "pending_drafts_count": pending_drafts_count,
            "low_stock_count": low_stock_count,
            "today_sales_revenue": today_sales_revenue,
            "pending_orders_count": pending_orders_count
        }