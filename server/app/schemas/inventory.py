from pydantic import BaseModel
from typing import Optional
from datetime import datetime

# 1. 재고 조회 응답 (부족 품목 표시 포함)
class InventoryResponse(BaseModel):
    id: int
    store_id: int
    product_id: int
    product_name: str
    quantity: int
    safety_stock: int
    is_low_stock: bool      # 안전재고보다 적은지 여부 (True면 알림 띄울 타겟)
    last_updated: datetime

    class Config:
        from_attributes = True

# 2. 입고(Receive) 처리 시 받을 데이터
class InventoryReceive(BaseModel):
    store_id: int
    product_id: int
    amount: int             # 입고 수량 (양수)
    notes: Optional[str] = "정상 입고"

# 3. 실사 조정/폐기(Adjust) 처리 시 받을 데이터
class InventoryAdjust(BaseModel):
    store_id: int
    product_id: int
    amount: int             # 변동 수량 (폐기면 -음수, 찾아냈으면 +양수 입력)
    change_type: str        # "ADJUST" 또는 "DISCARD" 등
    notes: Optional[str] = None