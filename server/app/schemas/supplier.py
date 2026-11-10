from pydantic import BaseModel
from typing import Optional

class SupplierBase(BaseModel):
    name: str
    contact_info: Optional[str] = None
    order_deadline: Optional[str] = None
    min_order_quantity: Optional[int] = 1

class SupplierCreate(SupplierBase):
    pass

class SupplierUpdate(BaseModel):
    name: Optional[str] = None
    contact_info: Optional[str] = None
    order_deadline: Optional[str] = None
    min_order_quantity: Optional[int] = None

class SupplierResponse(SupplierBase):
    id: int

    class Config:
        from_attributes = True