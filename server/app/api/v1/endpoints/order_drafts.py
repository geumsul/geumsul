"""발주 초안 API — 조회·수정·승인/반려 (초안 생성 로직은 AI 모듈 담당)."""
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentStore, CurrentUser, DbSession
from app.schemas.order_draft import (
    DraftApproveResponse,
    DraftStatus,
    DummyDraftResult,
    OrderDraftItemLogResponse,
    OrderDraftItemResponse,
    OrderDraftItemUpdate,
    OrderDraftResponse,
)
from app.services.order_draft_service import OrderDraftService
from app.services.order_view import draft_views, single_draft_item_view

router = APIRouter()


@router.get("/", response_model=List[OrderDraftResponse])
def get_order_drafts(
    store: CurrentStore,
    db: DbSession,
    status: Optional[DraftStatus] = Query(default=None, description="PENDING / APPROVED / REJECTED"),
):
    """내 매장 발주 초안 목록 (최신순). 품목명·단위·거래처·금액, 품목 수·합계 금액 포함."""
    return draft_views(db, store.id, OrderDraftService.get_drafts(db, store.id, status))


@router.get("/{draft_id}", response_model=OrderDraftResponse)
def get_order_draft(draft_id: int, store: CurrentStore, db: DbSession):
    """발주 초안 상세 (품목별 추천 수량·예측 근거·품목명·단위·거래처·금액 포함)."""
    return draft_views(db, store.id, [OrderDraftService.get_draft(db, store.id, draft_id)])[0]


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
    item = OrderDraftService.adjust_item_quantity(db, store.id, draft_id, item_id, data, user.id)
    return single_draft_item_view(db, store.id, item)


@router.post("/{draft_id}/approve", response_model=DraftApproveResponse)
def approve_draft(draft_id: int, store: CurrentStore, db: DbSession):
    """초안 승인 → 실제 발주(Order)가 자동 생성되고 order_id 를 돌려준다.

    수량은 사장님 수정값(없으면 AI 추천값)을 쓰고, 0개 품목은 발주에서 빠진다.
    """
    draft, order = OrderDraftService.approve_draft(db, store.id, draft_id)
    return {**draft_views(db, store.id, [draft])[0], "order_id": order.id}


@router.post("/{draft_id}/reject", response_model=OrderDraftResponse)
def reject_draft(draft_id: int, store: CurrentStore, db: DbSession):
    """초안 반려 (발주는 생성되지 않음)."""
    return draft_views(db, store.id, [OrderDraftService.reject_draft(db, store.id, draft_id)])[0]


@router.post(
    "/dummy",
    response_model=DummyDraftResult,
    description="[테스트용] AI 모듈이 초안을 생성해 줬다고 가정합니다. (내 매장 첫 번째 품목, 추천 10개)",
)
def create_dummy_draft(store: CurrentStore, db: DbSession):
    return OrderDraftService.create_dummy_draft(db, store.id)