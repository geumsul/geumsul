from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Quantity

# "HH:MM" 24시간 형식 (00:00 ~ 23:59)
DEADLINE_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"


class SupplierBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    contact_info: Optional[str] = Field(default=None, max_length=100)
    order_deadline: Optional[str] = Field(default=None, pattern=DEADLINE_PATTERN)
    min_order_quantity: Quantity = Field(default=Decimal("1"), ge=1)  # 기본값은 검증을 안 거치므로 Decimal 로


class SupplierCreate(SupplierBase):
    """store_id 는 받지 않는다. 로그인한 사장님의 매장으로 자동 지정."""


class SupplierUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    contact_info: Optional[str] = Field(default=None, max_length=100)
    order_deadline: Optional[str] = Field(default=None, pattern=DEADLINE_PATTERN)
    min_order_quantity: Optional[Quantity] = Field(default=None, ge=1)


class SupplierResponse(SupplierBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int