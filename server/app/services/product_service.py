from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.product import Product
from app.schemas.product import ProductCreate, ProductUpdate


class ProductService:
    @staticmethod
    def create_product(db: Session, store_id: int, data: ProductCreate) -> Product:
        product = Product(**data.model_dump(), store_id=store_id)
        db.add(product)
        db.commit()
        db.refresh(product)
        return product

    @staticmethod
    def get_products(db: Session, store_id: int) -> list[Product]:
        return db.query(Product).filter(Product.store_id == store_id).order_by(Product.id).all()

    @staticmethod
    def get_product(db: Session, store_id: int, product_id: int) -> Product:
        # 다른 매장의 품목은 "없는 것"으로 취급 → 존재 여부도 노출하지 않도록 404
        product = (
            db.query(Product)
            .filter(Product.id == product_id, Product.store_id == store_id)
            .first()
        )
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="품목을 찾을 수 없습니다.")
        return product

    @staticmethod
    def update_product(db: Session, store_id: int, product_id: int, data: ProductUpdate) -> Product:
        product = ProductService.get_product(db, store_id, product_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(product, key, value)
        db.commit()
        db.refresh(product)
        return product

    @staticmethod
    def delete_product(db: Session, store_id: int, product_id: int) -> None:
        product = ProductService.get_product(db, store_id, product_id)
        db.delete(product)
        db.commit()