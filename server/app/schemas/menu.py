from datetime import datetime
from typing import Annotated, List, Optional

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from app.models.enums import ProductUnit
from app.schemas.common import Quantity

# 레시피 사용량: 0 보다 커야 함 (예: 원두 18g, 시럽 7.5ml)
RecipeQuantity = Annotated[Quantity, Field(gt=0)]


class RecipeItemIn(BaseModel):
    product_id: int
    quantity: RecipeQuantity


def _check_no_duplicate_products(items: List[RecipeItemIn]) -> List[RecipeItemIn]:
    ids = [i.product_id for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("레시피에 같은 품목이 두 번 들어 있습니다. 하나로 합쳐서 보내주세요.")
    return items


# 레시피 목록: 같은 품목이 두 번 들어오면 422
RecipeList = Annotated[List[RecipeItemIn], AfterValidator(_check_no_duplicate_products)]


MENU_CATEGORY_MAX_LENGTH = 50


def _clean_category(value):
    """앞뒤 공백 제거, 빈 문자열은 null ("  커피 " → "커피", "" → None)"""
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _check_category_length(value: Optional[str]) -> Optional[str]:
    if value is not None and len(value) > MENU_CATEGORY_MAX_LENGTH:
        raise ValueError(f"분류는 {MENU_CATEGORY_MAX_LENGTH}자 이하로 입력해주세요.")
    return value


# 메뉴 분류: 자유 입력 문자열 (예: 커피 / 논커피 / 디저트). 없으면 null
MenuCategory = Annotated[
    Optional[str],
    BeforeValidator(_clean_category),
    AfterValidator(_check_category_length),
]


class MenuCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: MenuCategory = None
    price: Optional[int] = Field(default=None, ge=0)
    recipe: RecipeList = Field(default_factory=list)


class MenuUpdate(BaseModel):
    """보낸 필드만 수정. recipe 를 보내면 레시피 전체를 그 내용으로 교체한다."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    category: MenuCategory = None                 # null 을 보내면 분류 해제
    price: Optional[int] = Field(default=None, ge=0)
    recipe: Optional[RecipeList] = None


class RecipeItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    product_name: str
    unit: Optional[ProductUnit] = None
    quantity: Quantity


class MenuResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    name: str
    category: Optional[str] = None
    price: Optional[int] = None
    is_active: bool
    created_at: Optional[datetime] = None
    recipe: List[RecipeItemResponse] = []