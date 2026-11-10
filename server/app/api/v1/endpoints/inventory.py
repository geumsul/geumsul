"""재고 API — 로그인한 사장님 매장의 재고만 다룬다."""
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentStore, DbSession
from app.schemas.inventory import (
    InventoryAdjust,
    InventoryChangeResult,
    InventoryLogResponse,
    InventoryReceive,
    InventoryResponse,
)
from app.services.inventory_service import InventoryService

router = APIRouter()


@router.get("/", response_model=List[InventoryResponse])
def get_inventory(
    store: CurrentStore,
    db: DbSession,
    low_only: bool = Query(default=False, description="true 면 안전재고 이하 품목만"),
):
    """현재 재고 현황. 한 번도 입고 안 된 품목도 수량 0 으로 포함된다."""
    return InventoryService.get_inventory_status(db, store.id, low_only)


@router.get("/logs", response_model=List[InventoryLogResponse])
def get_inventory_logs(
    store: CurrentStore,
    db: DbSession,
    product_id: Optional[int] = Query(default=None, description="품목 id (없으면 전체)"),
    limit: int = Query(default=50, ge=1, le=500),
):
    """재고 변동 이력 (최신순)."""
    return InventoryService.get_logs(db, store.id, product_id, limit)


@router.post("/receive", response_model=InventoryChangeResult)
def receive_inventory(data: InventoryReceive, store: CurrentStore, db: DbSession):
    """수동 입고."""
    inv = InventoryService.receive_inventory(db, store.id, data)
    return {"message": "입고 처리되었습니다.", "product_id": inv.product_id, "current_quantity": inv.quantity}


@router.post("/adjust", response_model=InventoryChangeResult)
def adjust_inventory(data: InventoryAdjust, store: CurrentStore, db: DbSession):
    """실사 조정(ADJUST, +/-) 또는 폐기(DISCARD, 음수)."""
    inv = InventoryService.adjust_inventory(db, store.id, data)
    return {"message": "재고 조정이 완료되었습니다.", "product_id": inv.product_id, "current_quantity": inv.quantity}