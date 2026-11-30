from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict

from app.schemas.common import Quantity

OrderStatus = Literal["ORDERED", "DELIVERED"]


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    product_id: int
    quantity: Quantity


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    draft_id: Optional[int] = None   # 이 발주를 만든 초안
    status: str                      # ORDERED(발주완료) / DELIVERED(입고완료)
    created_at: datetime
    items: List[OrderItemResponse] = []