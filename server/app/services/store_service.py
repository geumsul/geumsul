from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.store import Store
from app.models.user import User
from app.schemas.store import StoreCreate, StoreUpdate


class StoreService:
    @staticmethod
    def get_by_owner(db: Session, owner_id: int) -> Store | None:
        return db.scalar(select(Store).where(Store.owner_id == owner_id))

    @staticmethod
    def create_store(db: Session, owner: User, data: StoreCreate) -> Store:
        if StoreService.get_by_owner(db, owner.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="이미 등록된 매장이 있습니다."
            )
        store = Store(**data.model_dump(), owner_id=owner.id)
        db.add(store)
        db.commit()
        db.refresh(store)
        return store

    @staticmethod
    def update_store(db: Session, store: Store, data: StoreUpdate) -> Store:
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(store, key, value)
        db.commit()
        db.refresh(store)
        return store