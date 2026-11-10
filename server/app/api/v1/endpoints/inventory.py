from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.db.session import get_db
from app.schemas.inventory import InventoryReceive, InventoryAdjust, InventoryResponse
from app.services.inventory_service import InventoryService

router = APIRouter()

@router.get("/", response_model=List[InventoryResponse])
def get_inventory(store_id: int, db: Session = Depends(get_db)):
    return InventoryService.get_inventory_status(db, store_id)

@router.post("/receive")
def receive_inventory(data: InventoryReceive, db: Session = Depends(get_db)):
    inv = InventoryService.receive_inventory(db, data)
    return {"message": "입고 처리되었습니다.", "current_quantity": inv.quantity}

@router.post("/adjust")
def adjust_inventory(data: InventoryAdjust, db: Session = Depends(get_db)):
    inv = InventoryService.adjust_inventory(db, data)
    return {"message": "재고 조정이 완료되었습니다.", "current_quantity": inv.quantity}