from pydantic import BaseModel
from typing import Optional

class ProductBase(BaseModel):
    name: str
    unit: Optional[str] = None
    safety_stock: Optional[int] = 0
    lead_time: Optional[int] = 1
    expiration_date: Optional[int] = None
    supplier_id: Optional[int] = None

class ProductCreate(ProductBase):
    store_id: int  # 생성 시 매장 ID 필수 (임시로 직접 받음, 추후 CurrentUser에서 추출)

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    unit: Optional[str] = None
    safety_stock: Optional[int] = None
    lead_time: Optional[int] = None
    expiration_date: Optional[int] = None
    supplier_id: Optional[int] = None

class ProductResponse(ProductBase):
    id: int
    store_id: int

    class Config:
        from_attributes = True