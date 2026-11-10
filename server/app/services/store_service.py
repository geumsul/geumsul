from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.store import Store
from app.schemas.store import StoreCreate, StoreUpdate

class StoreService:
    @staticmethod
    def create_store(db: Session, store: StoreCreate):
        db_store = Store(**store.model_dump())
        db.add(db_store)
        db.commit()
        db.refresh(db_store)
        return db_store

    @staticmethod
    def get_stores(db: Session):
        return db.query(Store).all()

    @staticmethod
    def get_store(db: Session, store_id: int):
        db_store = db.query(Store).filter(Store.id == store_id).first()
        if not db_store:
            raise HTTPException(status_code=404, detail="매장을 찾을 수 없습니다.")
        return db_store

    @staticmethod
    def update_store(db: Session, store_id: int, store: StoreUpdate):
        db_store = db.query(Store).filter(Store.id == store_id).first()
        if not db_store:
            raise HTTPException(status_code=404, detail="매장을 찾을 수 없습니다.")
        
        update_data = store.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(db_store, key, value)
            
        db.commit()
        db.refresh(db_store)
        return db_store