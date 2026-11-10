from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.db.session import get_db
from app.schemas.store import StoreCreate, StoreUpdate, StoreResponse
from app.services.store_service import StoreService

router = APIRouter()

@router.post("/", response_model=StoreResponse)
def create_store(store: StoreCreate, db: Session = Depends(get_db)):
    return StoreService.create_store(db, store)

@router.get("/", response_model=List[StoreResponse])
def get_stores(db: Session = Depends(get_db)):
    return StoreService.get_stores(db)

@router.get("/{store_id}", response_model=StoreResponse)
def get_store(store_id: int, db: Session = Depends(get_db)):
    return StoreService.get_store(db, store_id)

@router.put("/{store_id}", response_model=StoreResponse)
def update_store(store_id: int, store: StoreUpdate, db: Session = Depends(get_db)):
    return StoreService.update_store(db, store_id, store)