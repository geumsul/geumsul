"""발주 API — 승인된 초안으로 자동 생성된 발주의 조회·입고 처리."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentStore, DbSession
from app.schemas.order import OrderResponse, OrderStatus, OrderSummaryResponse
from app.services.order_service import OrderService
from app.services.order_view import order_views

router = APIRouter()


@router.get("/", response_model=List[OrderResponse])
def get_orders(
    store: CurrentStore,
    db: DbSession,
    status: Optional[OrderStatus] = Query(default=None, description="ORDERED / DELIVERED"),
    date_from: Optional[date] = Query(default=None, alias="from", description="조회 시작일 YYYY-MM-DD (한국 시간, 포함)"),
    date_to: Optional[date] = Query(default=None, alias="to", description="조회 종료일 YYYY-MM-DD (한국 시간, 포함)"),
):
    """내 매장 발주 이력 (최신순). 품목명·단위·거래처·금액, 품목 수·합계 금액 포함.

    from / to 는 한국 시간 발주일 기준, 양 끝 포함 (#120). from 이 to 보다 늦으면 400.
    """
    return order_views(db, store.id, OrderService.get_orders(db, store.id, status, date_from, date_to))


@router.get("/summary", response_model=OrderSummaryResponse)
def get_orders_summary(
    store: CurrentStore,
    db: DbSession,
    month: Optional[str] = Query(
        default=None, pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$", description="YYYY-MM (한국 시간). 없으면 이번 달"
    ),
):
    """한 달 발주 집계: 발주 건수, 발주 금액 합, 입고 대기 건수 (#120)."""
    return OrderService.get_monthly_summary(db, store.id, month)


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(order_id: int, store: CurrentStore, db: DbSession):
    """발주 상세 (품목명·단위·거래처·수량·금액·상태)."""
    return order_views(db, store.id, [OrderService.get_order(db, store.id, order_id)])[0]


@router.post("/{order_id}/receive", response_model=OrderResponse)
def receive_order(order_id: int, store: CurrentStore, db: DbSession):
    """입고 처리 → 발주 품목 수량만큼 재고 자동 증가, 상태 DELIVERED."""
    return order_views(db, store.id, [OrderService.receive_order(db, store.id, order_id)])[0]