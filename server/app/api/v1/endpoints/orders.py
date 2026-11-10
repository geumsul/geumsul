from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.db.session import get_db
from app.schemas.order import OrderResponse
from app.services.order_service import OrderService

router = APIRouter()

@router.post("/from-draft/{draft_id}", response_model=OrderResponse)
def create_order(draft_id: int, store_id: int, db: Session = Depends(get_db)):
    return OrderService.create_order_from_draft(db, draft_id, store_id)

@router.get("/", response_model=List[OrderResponse])
def get_orders(store_id: int, db: Session = Depends(get_db)):
    return OrderService.get_orders(db, store_id)

@router.post("/{order_id}/receive", response_model=OrderResponse)
def receive_order(order_id: int, store_id: int, db: Session = Depends(get_db)):
    return OrderService.receive_order(db, order_id, store_id)