from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ProductBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    unit: Optional[str] = None                          # 단위 (kg, box, ea)
    safety_stock: int = Field(default=0, ge=0)          # 안전재고
    lead_time: int = Field(default=1, ge=0)             # 리드타임(일)
    expiration_date: Optional[int] = Field(default=None, ge=0)  # 유통기한(일)
    supplier_id: Optional[int] = None                   # 거래처


class ProductCreate(ProductBase):
    """store_id 는 받지 않는다. 로그인한 사장님의 매장으로 자동 지정."""


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    unit: Optional[str] = None
    safety_stock: Optional[int] = Field(default=None, ge=0)
    lead_time: Optional[int] = Field(default=None, ge=0)
    expiration_date: Optional[int] = Field(default=None, ge=0)
    supplier_id: Optional[int] = None


class ProductResponse(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int