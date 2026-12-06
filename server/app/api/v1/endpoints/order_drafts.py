"""발주 초안 API — 예측 기반 생성(#65)·조회·수정·승인/반려."""
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentStore, CurrentUser, DbSession
from app.schemas.order_draft import (
    DraftApproveResponse,
    DraftGenerateResult,
    DraftStatus,
    DummyDraftResult,
    OrderDraftItemLogResponse,
    OrderDraftItemResponse,
    OrderDraftItemUpdate,
    OrderDraftResponse,
)
from app.services.draft_generation_service import DraftGenerationService
from app.services.order_draft_service import OrderDraftService
from app.services.order_view import draft_views, order_views, single_draft_item_view

router = APIRouter()


@router.post("/generate", response_model=DraftGenerateResult)
def generate_order_draft(store: CurrentStore, db: DbSession):
    """예측(forecasts) 기반 발주 초안 생성 (#65).

    - 품목별 기간 = 리드타임 + 발주주기 (오늘부터)
    - 예측 재료 수요 = Σ (기간 내 메뉴별 예측 판매량 × 레시피 사용량), 활성 모델 버전만
    - 부족분 = max(0, 예측 재료 수요 + 안전재고 − 현재 재고 − 입고 예정) → 묶음 단위로 올림
    - 오늘 대기(PENDING) 중인 초안이 있으면 새로 만들지 않고 갱신
    - 매장당 대기 초안은 1개: 이전 날짜 대기 초안은 만료(EXPIRED) 처리, expired_draft_ids 로 알려 줌 (#79)
    - 사장님이 고친 수량: 추천이 그대로면 유지, 바뀌었으면 초기화 (#78).
      초기화한 품목은 reset_item_ids, 품목의 adjustment_reset·previous_adjusted_quantity 로 알려 줌
    - 예측이 없는 메뉴는 skipped_menus 로 알려 줌
    """
    return DraftGenerationService.generate(db, store.id)


@router.get("/", response_model=List[OrderDraftResponse])
def get_order_drafts(
    store: CurrentStore,
    db: DbSession,
    status: Optional[DraftStatus] = Query(default=None, description="PENDING / APPROVED / REJECTED / EXPIRED"),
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
    """초안 승인 → 품목의 거래처별로 발주(Order)를 나눠 자동 생성한다 (#65).

    - 수량은 사장님 수정값(없으면 추천값), 0개 품목은 발주에서 빠짐
    - 발주할 품목 중 거래처가 지정되지 않은 게 있으면 400 (detail 에 품목명 목록), 초안은 PENDING 유지
    - 응답: order_ids(전부), orders(상세), order_id(첫 번째, 예전 응답 호환용)
    - 이미 승인된 초안 409, 반려된 초안 400
    """
    draft, orders = OrderDraftService.approve_draft(db, store.id, draft_id)
    return {
        **draft_views(db, store.id, [draft])[0],
        "order_id": orders[0].id,
        "order_ids": [o.id for o in orders],
        "orders": order_views(db, store.id, orders),
    }


@router.post("/{draft_id}/reject", response_model=OrderDraftResponse)
def reject_draft(draft_id: int, store: CurrentStore, db: DbSession):
    """초안 반려 (발주는 생성되지 않음)."""
    return draft_views(db, store.id, [OrderDraftService.reject_draft(db, store.id, draft_id)])[0]


@router.post(
    "/dummy",
    response_model=DummyDraftResult,
    description="[개발용] 화면 확인용 가짜 초안 (내 매장 첫 번째 품목, 추천 10개). 기존 대기 초안은 만료 처리 (#79). 운영에서는 POST /order-drafts/generate 를 쓴다.",
)
def create_dummy_draft(store: CurrentStore, db: DbSession):
    return OrderDraftService.create_dummy_draft(db, store.id)