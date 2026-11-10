from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class OrderDraftItemBase(BaseModel):
    product_id: int
    suggested_quantity: int
    adjusted_quantity: Optional[int] = None
    predict_reason: Optional[str] = None

class OrderDraftItemResponse(OrderDraftItemBase):
    id: int
    draft_id: int

    class Config:
        from_attributes = True

class OrderDraftItemUpdate(BaseModel):
    adjusted_quantity: int  # 사장님이 수정할 수량

class OrderDraftResponse(BaseModel):
    id: int
    store_id: int
    status: str
    created_at: datetime
    items: List[OrderDraftItemResponse] = []

    class Config:
        from_attributes = True