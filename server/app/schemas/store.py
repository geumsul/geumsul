from pydantic import BaseModel
from typing import Optional

# 공통 속성
class StoreBase(BaseModel):
    name: str
    business_type: Optional[str] = None
    address: Optional[str] = None
    operating_days: Optional[str] = None

# 생성할 때 받는 데이터
class StoreCreate(StoreBase):
    owner_id: Optional[int] = None # 임시로 직접 입력받음 (추후 토큰에서 추출)

# 수정할 때 받는 데이터
class StoreUpdate(BaseModel):
    name: Optional[str] = None
    business_type: Optional[str] = None
    address: Optional[str] = None
    operating_days: Optional[str] = None

# 응답으로 내보낼 데이터 (response_model 적용용)
class StoreResponse(StoreBase):
    id: int
    owner_id: Optional[int] = None

    class Config:
        from_attributes = True