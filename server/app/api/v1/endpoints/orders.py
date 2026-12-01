"""발주 API — 승인된 초안으로 자동 생성된 발주의 조회·입고 처리."""
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentStore, DbSession
from app.schemas.order import OrderResponse, OrderStatus
from app.services.order_service import OrderService
from app.services.order_view import order_views

router = APIRouter()


@router.get("/", response_model=List[OrderResponse])
def get_orders(
    store: CurrentStore,
    db: DbSession,
    status: Optional[OrderStatus] = Query(default=None, description="ORDERED / DELIVERED"),
):
    """내 매장 발주 이력 (최신순). 품목명·단위·거래처·금액, 품목 수·합계 금액 포함."""
    return order_views(db, store.id, OrderService.get_orders(db, store.id, status))


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(order_id: int, store: CurrentStore, db: DbSession):
    """발주 상세 (품목명·단위·거래처·수량·금액·상태)."""
    return order_views(db, store.id, [OrderService.get_order(db, store.id, order_id)])[0]


@router.post("/{order_id}/receive", response_model=OrderResponse)
def receive_order(order_id: int, store: CurrentStore, db: DbSession):
    """입고 처리 → 발주 품목 수량만큼 재고 자동 증가, 상태 DELIVERED."""
    return order_views(db, store.id, [OrderService.receive_order(db, store.id, order_id)])[0]