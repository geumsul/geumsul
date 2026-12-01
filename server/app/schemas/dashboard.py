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


# ---------- 프론트 화면 구조용 (#54) ----------

class TodayDraft(BaseModel):
    """오늘(한국 시간) 만들어진 발주 초안 중 가장 최근 것."""
    id: int
    item_count: int                  # 품목 수
    amount: Optional[int] = None     # 예상 금액 (단가 있는 품목 합, 하나도 없으면 null)
    status: str                      # PENDING / APPROVED / REJECTED


class ShortageItem(BaseModel):
    """재고 부족 품목 (안전재고 이하, 많이 부족한 순)."""
    item_id: int                     # = product_id
    name: str
    stock: Quantity                  # 현재 재고
    safety_stock: Quantity
    unit: Optional[ProductUnit] = None


class DailySales(BaseModel):
    date: date
    amount: int                      # 그날 매출 합계 (원), 판매 없으면 0


class DashboardSummaryResponse(BaseModel):
    today: date                          # 기준 날짜 (한국 시간)

    # ---- 프론트 화면 구조 (#54) ----
    today_draft: Optional[TodayDraft] = None              # 오늘 발주 초안 (없으면 null)
    shortages: List[ShortageItem] = []                    # 부족 품목 (최대 10개)
    weekly_order_amount: Optional[int] = None             # 이번 주(월~오늘) 발주액. 발주 없으면 0, 단가 있는 품목이 없으면 null
    weekly_order_change_rate: Optional[float] = None      # 지난주 같은 기간 대비 % (소수 첫째 자리). 비교 불가면 null
    weekly_sales: List[DailySales] = []                   # 최근 7일 일별 매출 (오래된 날 → 오늘)
    weather: None = None                                  # 이번 범위에서 제외 (항상 null)

    # ---- 기존 필드 (어떤 것을 남길지는 #53 프론트 연동과 맞춰서 결정) ----
    # 발주
    pending_drafts_count: int            # 승인 대기 중인 AI 발주 초안 수
    pending_orders_count: int            # 발주했지만 아직 입고 안 된 건수
    this_week_order_count: int           # 이번 주(월~오늘) 발주 건수
    this_week_order_quantity: Quantity   # 이번 주 발주 품목 수량 합계
    this_week_order_amount: Optional[int] = None  # 이번 주 발주액 (= weekly_order_amount)

    # 재고
    low_stock_count: int                 # 안전재고 이하 품목 수 (미입고 품목 포함)
    low_stock_items: List[LowStockItem]  # 부족 품목 (부족한 순, 최대 10개)

    # 매출 · 알림
    today_sales_revenue: int             # 오늘 매출 합계
    unread_alerts_count: int             # 안 읽은 알림 수