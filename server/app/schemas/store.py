from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class StoreBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    business_type: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = Field(default=None, max_length=255)
    operating_days: Optional[str] = Field(default=None, max_length=50)


class StoreCreate(StoreBase):
    """owner_id 는 받지 않는다. 로그인한 사장님(토큰)으로 자동 연결."""


class StoreUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    business_type: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = Field(default=None, max_length=255)
    operating_days: Optional[str] = Field(default=None, max_length=50)


class StoreResponse(StoreBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    created_at: datetime