"""발주 초안 API — 조회·수정·승인/반려 (초안 생성 로직은 AI 모듈 담당)."""
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentStore, CurrentUser, DbSession
from app.schemas.order_draft import (
    DraftStatus,
    DummyDraftResult,
    OrderDraftItemLogResponse,
    OrderDraftItemResponse,
    OrderDraftItemUpdate,
    OrderDraftResponse,
)
from app.services.order_draft_service import OrderDraftService

router = APIRouter()


@router.get("/", response_model=List[OrderDraftResponse])
def get_order_drafts(
    store: CurrentStore,
    db: DbSession,
    status: Optional[DraftStatus] = Query(default=None, description="PENDING / APPROVED / REJECTED"),
):
    """내 매장 발주 초안 목록 (최신순, 예측 근거 포함)."""
    return OrderDraftService.get_drafts(db, store.id, status)


@router.get("/{draft_id}", response_model=OrderDraftResponse)
def get_order_draft(draft_id: int, store: CurrentStore, db: DbSession):
    """발주 초안 상세 (품목별 추천 수량·예측 근거 포함)."""
    return OrderDraftService.get_draft(db, store.id, draft_id)


@router.get("/{draft_id}/history", response_model=List[OrderDraftItemLogResponse])
def get_order_draft_history(draft_id: int, store: CurrentStore, db: DbSession):
    """초안의 수량 수정 이력 (오래된 순). AI 추천 → 사장님 수정 값을 확인할 수 있다."""
    return OrderDraftService.get_item_logs(db, store.id, draft_id)


@router.patch("/{draft_id}/items/{item_id}", response_model=OrderDraftItemResponse)
def adjust_draft_item(
    draft_id: int,
    item_id: int,
    data: OrderDraftItemUpdate,
    store: CurrentStore,
    user: CurrentUser,
    db: DbSession,
):
    """초안 품목 수량 수정 (대기 중인 초안만 가능). 수정할 때마다 이력이 저장된다."""
    return OrderDraftService.adjust_item_quantity(db, store.id, draft_id, item_id, data, user.id)


@router.post("/{draft_id}/approve", response_model=OrderDraftResponse)
def approve_draft(draft_id: int, store: CurrentStore, db: DbSession):
    return OrderDraftService.update_draft_status(db, store.id, draft_id, "APPROVED")


@router.post("/{draft_id}/reject", response_model=OrderDraftResponse)
def reject_draft(draft_id: int, store: CurrentStore, db: DbSession):
    return OrderDraftService.update_draft_status(db, store.id, draft_id, "REJECTED")


@router.post(
    "/dummy",
    response_model=DummyDraftResult,
    description="[테스트용] AI 모듈이 초안을 생성해 줬다고 가정합니다. (내 매장 첫 번째 품목, 추천 10개)",
)
def create_dummy_draft(store: CurrentStore, db: DbSession):
    return OrderDraftService.create_dummy_draft(db, store.id)