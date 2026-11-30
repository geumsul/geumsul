from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Quantity

DraftStatus = Literal["PENDING", "APPROVED", "REJECTED"]


class OrderDraftItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    draft_id: int
    product_id: int
    suggested_quantity: Quantity                    # AI 추천 수량
    adjusted_quantity: Optional[Quantity] = None    # 사장님 수정 수량 (수정 안 했으면 null)
    predict_reason: Optional[str] = None       # AI 예측 근거


class OrderDraftItemUpdate(BaseModel):
    adjusted_quantity: Quantity = Field(ge=0, description="사장님이 수정할 수량 (0 = 이번엔 발주 안 함, 소수 셋째 자리까지)")


class OrderDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    status: str            # PENDING(대기) / APPROVED(승인) / REJECTED(반려)
    created_at: datetime
    items: List[OrderDraftItemResponse] = []


class OrderDraftItemLogResponse(BaseModel):
    """수량 수정 이력 1건 (AI 피드백 학습용)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    draft_id: int
    item_id: int
    product_id: int
    suggested_quantity: Quantity  # AI 추천 수량
    before_quantity: Quantity     # 수정 전
    after_quantity: Quantity      # 수정 후
    changed_by: Optional[int] = None
    created_at: Optional[datetime] = None


class DummyDraftResult(BaseModel):
    message: str
    draft_id: int
    item_id: int


class DraftApproveResponse(OrderDraftResponse):
    """승인 결과 = 초안 + 자동 생성된 발주 id"""
    order_id: int