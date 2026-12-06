from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict

from app.models.enums import ProductUnit
from app.schemas.common import Quantity

OrderStatus = Literal["ORDERED", "DELIVERED"]


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    product_id: int
    quantity: Quantity

    # ---- 프론트 표시용 (#54) ----
    product_name: Optional[str] = None
    unit: Optional[ProductUnit] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    unit_price: Optional[int] = None      # 묶음 1개 가격 (원)
    pack_size: Optional[Quantity] = None  # 묶음 1개에 든 기본 단위 수량
    amount: Optional[int] = None          # 금액 = 수량 ÷ pack_size × unit_price (단가 없으면 null)
    # 입고 예정일 (#114) = 발주일(KST) + 발주 시점 리드타임(#121, 이전 발주는 품목의 현재 리드타임). 리드타임 없으면 null
    expected_arrival_date: Optional[date] = None


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    draft_id: Optional[int] = None   # 이 발주를 만든 초안
    status: str                      # ORDERED(발주완료) / DELIVERED(입고완료)
    created_at: datetime
    # 이 발주의 거래처 = 발주 시점에 저장한 값 (#80). 품목의 거래처를 바꿔도 과거 발주는 그대로.
    # 거래처를 삭제하면 supplier_id 는 null, supplier_name 은 남음. #65 이전에 거래처가 섞여 있던 발주는 둘 다 null
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    item_count: int = 0                    # 품목 수 (#54)
    total_amount: Optional[int] = None     # 합계 금액 (#54)
    # 입고 예정일 (#114) = 품목 입고 예정일 중 가장 늦은 날. 리드타임 있는 품목이 없으면 null
    expected_arrival_date: Optional[date] = None
    items: List[OrderItemResponse] = []


class OrderSummaryResponse(BaseModel):
    """한 달(한국 시간) 발주 집계 (#120). GET /orders/summary?month=YYYY-MM"""
    month: str                             # 집계한 달 (YYYY-MM)
    start_date: date                       # 그 달 1일
    end_date: date                         # 그 달 마지막 날
    order_count: int                       # 그 달 발주 건수
    # 그 달 발주 금액 합 (단가 있는 품목만). 발주 없으면 0, 단가 있는 품목이 하나도 없으면 null
    total_amount: Optional[int] = None
    pending_count: int                     # 그 달 발주 중 아직 입고 안 된(ORDERED) 건수