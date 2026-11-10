from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.supplier import Supplier
from app.schemas.supplier import SupplierCreate, SupplierUpdate


class SupplierService:
    @staticmethod
    def create_supplier(db: Session, store_id: int, data: SupplierCreate) -> Supplier:
        supplier = Supplier(**data.model_dump(), store_id=store_id)
        db.add(supplier)
        db.commit()
        db.refresh(supplier)
        return supplier

    @staticmethod
    def get_suppliers(db: Session, store_id: int) -> list[Supplier]:
        return db.query(Supplier).filter(Supplier.store_id == store_id).order_by(Supplier.id).all()

    @staticmethod
    def get_supplier(db: Session, store_id: int, supplier_id: int) -> Supplier:
        # 다른 매장의 거래처는 "없는 것"으로 취급 → 404
        supplier = (
            db.query(Supplier)
            .filter(Supplier.id == supplier_id, Supplier.store_id == store_id)
            .first()
        )
        if not supplier:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="거래처를 찾을 수 없습니다.")
        return supplier

    @staticmethod
    def update_supplier(db: Session, store_id: int, supplier_id: int, data: SupplierUpdate) -> Supplier:
        supplier = SupplierService.get_supplier(db, store_id, supplier_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(supplier, key, value)
        db.commit()
        db.refresh(supplier)
        return supplier

    @staticmethod
    def delete_supplier(db: Session, store_id: int, supplier_id: int) -> None:
        supplier = SupplierService.get_supplier(db, store_id, supplier_id)

        # 이 거래처를 쓰던 품목은 지우지 않고 "거래처 미지정" 상태로 돌린다
        db.query(Product).filter(
            Product.store_id == store_id, Product.supplier_id == supplier.id
        ).update({Product.supplier_id: None}, synchronize_session=False)

        db.delete(supplier)
        db.commit()