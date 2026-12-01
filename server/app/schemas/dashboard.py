from datetime import date
from typing import List, Optional

from pydantic import BaseModel

from app.models.enums import ProductUnit
from app.schemas.common import Quantity


class LowStockItem(BaseModel):
    product_id: int
    product_name: str
    unit: Optional[ProductUnit] = None
    quantity: Quantity
    safety_stock: Quantity


class DashboardSummaryResponse(BaseModel):
    today: date                          # 기준 날짜 (한국 시간)

    # 발주
    pending_drafts_count: int            # 승인 대기 중인 AI 발주 초안 수
    pending_orders_count: int            # 발주했지만 아직 입고 안 된 건수
    this_week_order_count: int           # 이번 주(월~오늘) 발주 건수
    this_week_order_quantity: Quantity   # 이번 주 발주 품목 수량 합계
    this_week_order_amount: Optional[int] = None  # 이번 주 발주액 — 단가 필드 확정 전까지 null

    # 재고
    low_stock_count: int                 # 안전재고 이하 품목 수 (미입고 품목 포함)
    low_stock_items: List[LowStockItem]  # 부족 품목 (부족한 순, 최대 10개)

    # 매출 · 알림
    today_sales_revenue: int             # 오늘 매출 합계
    unread_alerts_count: int             # 안 읽은 알림 수