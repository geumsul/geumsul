from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.product import Product
from app.schemas.product import ProductCreate, ProductUpdate

class ProductService:
    @staticmethod
    def create_product(db: Session, product: ProductCreate):
        db_product = Product(**product.model_dump())
        db.add(db_product)
        db.commit()
        db.refresh(db_product)
        return db_product

    @staticmethod
    def get_products(db: Session, store_id: int):
        # 특정 매장(store_id)의 품목만 가져오도록 필터링 추가
        return db.query(Product).filter(Product.store_id == store_id).all()

    @staticmethod
    def get_product(db: Session, product_id: int):
        db_product = db.query(Product).filter(Product.id == product_id).first()
        if not db_product:
            raise HTTPException(status_code=404, detail="품목을 찾을 수 없습니다.")
        return db_product

    @staticmethod
    def update_product(db: Session, product_id: int, product: ProductUpdate):
        db_product = ProductService.get_product(db, product_id)
        update_data = product.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(db_product, key, value)
        db.commit()
        db.refresh(db_product)
        return db_product
        
    @staticmethod
    def delete_product(db: Session, product_id: int):
        db_product = ProductService.get_product(db, product_id)
        db.delete(db_product)
        db.commit()