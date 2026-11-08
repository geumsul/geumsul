from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.product import ProductCreate, ProductUpdate
from app.services.product_service import ProductService

router = APIRouter()

@router.post("/")
def create_product(product: ProductCreate, db: Session = Depends(get_db)):
    data = ProductService.create_product(db, product)
    return {"message": "품목이 등록되었습니다.", "data": data}

@router.get("/")
def get_products(db: Session = Depends(get_db)):
    data = ProductService.get_products(db)
    return {"data": data}

@router.get("/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    data = ProductService.get_product(db, product_id)
    return {"data": data}

@router.put("/{product_id}")
def update_product(product_id: int, product: ProductUpdate, db: Session = Depends(get_db)):
    data = ProductService.update_product(db, product_id, product)
    return {"message": "품목이 수정되었습니다.", "data": data}

@router.delete("/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    data = ProductService.delete_product(db, product_id)
    return {"message": "품목이 삭제되었습니다.", "data": data}