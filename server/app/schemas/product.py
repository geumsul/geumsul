from decimal import Decimal
from typing import Annotated, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ProductCategory, ProductUnit
from app.schemas.common import Quantity

# 묶음 단위: 0 보다 커야 함 (예: 1000 = 1kg 봉지, 6 = 컵 6개 묶음)
PackSize = Annotated[Quantity, Field(gt=0)]


class ProductBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    unit: Optional[ProductUnit] = None                  # 기본 단위 (g / ml / ea)
    category: Optional[ProductCategory] = None          # 카테고리
    unit_price: Optional[int] = Field(default=None, ge=0)  # 단가(원) — 묶음 1개 가격
    pack_size: Optional[PackSize] = None                # 묶음 1개에 든 기본 단위 수량
    safety_stock: Quantity = Field(default=Decimal("0"), ge=0)  # 안전재고 (기본값은 검증을 안 거치므로 Decimal 로)
    lead_time: int = Field(default=1, ge=0)             # 리드타임(일)
    order_cycle_days: int = Field(default=1, ge=1, le=365)  # 발주주기(일) — 며칠마다 발주하는지 (#65)
    expiration_date: Optional[int] = Field(default=None, ge=0)  # 유통기한(일)
    supplier_id: Optional[int] = None                   # 거래처


class ProductCreate(ProductBase):
    """store_id 는 받지 않는다. 로그인한 사장님의 매장으로 자동 지정."""


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    unit: Optional[ProductUnit] = None
    category: Optional[ProductCategory] = None
    unit_price: Optional[int] = Field(default=None, ge=0)
    pack_size: Optional[PackSize] = None
    safety_stock: Optional[Quantity] = Field(default=None, ge=0)
    lead_time: Optional[int] = Field(default=None, ge=0)
    order_cycle_days: Optional[int] = Field(default=None, ge=1, le=365)
    expiration_date: Optional[int] = Field(default=None, ge=0)
    supplier_id: Optional[int] = None

    # DB 에서 NOT NULL 인 컬럼은 null 로 보내면 500(NOT NULL 위반) 대신 422 로 막는다.
    # (필드를 아예 보내지 않는 것은 괜찮다 — 그 경우 검증기가 실행되지 않고 기존 값이 유지된다)
    @field_validator("name", "order_cycle_days")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("null 로 바꿀 수 없습니다. 값을 빼고 보내거나 올바른 값을 넣어주세요.")
        return value


class ProductResponse(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    is_active: bool = True   # false = 삭제된 품목 (include_inactive=true 로 조회할 때만 나옴)


class OptionItem(BaseModel):
    value: str   # API 로 보내는 값 (예: "ea")
    label: str   # 화면에 보여줄 이름 (예: "개")


class ProductOptionsResponse(BaseModel):
    """품목 등록 화면의 선택지 (단위, 카테고리)."""
    units: List[OptionItem]
    categories: List[OptionItem]