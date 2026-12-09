"""매장 일정 스키마 (#141)."""
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator, model_validator

from app.models.enums import StoreEventType
from app.schemas.common import Quantity

# 행사 배율: 0 보다 크고 소수 셋째 자리까지 (DB numeric(6,3), 최대 999.999)
Multiplier = Annotated[
    Decimal,
    Field(gt=0, max_digits=6, decimal_places=3),
    PlainSerializer(float, return_type=float, when_used="json"),
]


class StoreEventCreate(BaseModel):
    """일정 등록. 유형별 필수 값

    - GROUP_ORDER(단체 주문): category, quantity(> 0) 필수 / multiplier 없음
    - EVENT(행사): category, multiplier(> 0) 필수 / quantity 없음
    - CLOSED(휴무): category·quantity·multiplier 모두 없음 (매장 전체)
    """
    event_date: date
    event_type: StoreEventType
    category: Optional[str] = Field(default=None, max_length=50, description="메뉴 분류 (menus.category)")
    quantity: Optional[Annotated[Quantity, Field(gt=0)]] = Field(default=None, description="단체 주문 수량 (메뉴 개수)")
    multiplier: Optional[Multiplier] = Field(default=None, description="행사 배율 (예: 1.5)")
    memo: Optional[str] = Field(default=None, max_length=200)

    @field_validator("category", "memo", mode="before")
    @classmethod
    def strip_blank(cls, value):
        """앞뒤 공백 제거, 빈 문자열은 null"""
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @model_validator(mode="after")
    def check_fields_by_type(self):
        if self.event_type == StoreEventType.CLOSED:
            if self.category is not None or self.quantity is not None or self.multiplier is not None:
                raise ValueError("휴무(CLOSED)는 매장 전체라서 category·quantity·multiplier 를 보내지 않습니다.")
            return self
        if self.category is None:
            raise ValueError("단체 주문·행사는 메뉴 분류(category)가 필요합니다.")
        if self.event_type == StoreEventType.GROUP_ORDER:
            if self.quantity is None:
                raise ValueError("단체 주문(GROUP_ORDER)은 수량(quantity)이 필요합니다.")
            if self.multiplier is not None:
                raise ValueError("단체 주문(GROUP_ORDER)에는 배율(multiplier)을 보내지 않습니다.")
        if self.event_type == StoreEventType.EVENT:
            if self.multiplier is None:
                raise ValueError("행사(EVENT)는 배율(multiplier)이 필요합니다.")
            if self.quantity is not None:
                raise ValueError("행사(EVENT)에는 수량(quantity)을 보내지 않습니다.")
        return self


class StoreEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_date: date
    event_type: StoreEventType
    category: Optional[str] = None
    quantity: Optional[Quantity] = None
    multiplier: Optional[Multiplier] = None
    memo: Optional[str] = None
    created_at: Optional[datetime] = None