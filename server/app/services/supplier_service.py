from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.supplier import Supplier
from app.schemas.supplier import SupplierCreate, SupplierUpdate

class SupplierService:
    @staticmethod
    def create_supplier(db: Session, supplier: SupplierCreate):
        db_supplier = Supplier(**supplier.model_dump())
        db.add(db_supplier)
        db.commit()
        db.refresh(db_supplier)
        return db_supplier

    @staticmethod
    def get_suppliers(db: Session):
        return db.query(Supplier).all()

    @staticmethod
    def get_supplier(db: Session, supplier_id: int):
        db_supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
        if not db_supplier:
            raise HTTPException(status_code=404, detail="거래처를 찾을 수 없습니다.")
        return db_supplier

    @staticmethod
    def update_supplier(db: Session, supplier_id: int, supplier: SupplierUpdate):
        db_supplier = SupplierService.get_supplier(db, supplier_id)
        update_data = supplier.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(db_supplier, key, value)
        db.commit()
        db.refresh(db_supplier)
        return db_supplier