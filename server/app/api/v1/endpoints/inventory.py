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
    InventoryStocktake,
    InventoryStocktakeResult,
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


@router.post("/stocktake", response_model=InventoryStocktakeResult)
def stocktake_inventory(data: InventoryStocktake, store: CurrentStore, db: DbSession):
    """재고 실사. 실제로 센 수량(actual_quantity)을 보내면 재고를 그 값으로 맞추고,
    차이(실제 - 장부)를 inventory_logs 에 ADJUST 로 남긴다.

    예) 장부 1000g, 실제 850g → difference -150, 재고 850
    """
    return InventoryService.stocktake(db, store.id, data)


@router.post("/adjust", response_model=InventoryChangeResult)
def adjust_inventory(data: InventoryAdjust, store: CurrentStore, db: DbSession):
    """폐기(DISCARD). amount 는 음수 (예: -3). 실사는 POST /inventory/stocktake 를 사용."""
    inv = InventoryService.adjust_inventory(db, store.id, data)
    return {"message": "폐기 처리되었습니다.", "product_id": inv.product_id, "current_quantity": inv.quantity}