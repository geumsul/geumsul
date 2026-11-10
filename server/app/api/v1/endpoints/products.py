"""품목 API — 로그인한 사장님 매장의 품목만 다룬다."""
from typing import List

from fastapi import APIRouter, status

from app.api.deps import CurrentStore, DbSession
from app.schemas.product import ProductCreate, ProductResponse, ProductUpdate
from app.services.product_service import ProductService

router = APIRouter()


@router.post("/", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(data: ProductCreate, store: CurrentStore, db: DbSession):
    return ProductService.create_product(db, store.id, data)


@router.get("/", response_model=List[ProductResponse])
def get_products(store: CurrentStore, db: DbSession):
    return ProductService.get_products(db, store.id)


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, store: CurrentStore, db: DbSession):
    return ProductService.get_product(db, store.id, product_id)


@router.put("/{product_id}", response_model=ProductResponse)
def update_product(product_id: int, data: ProductUpdate, store: CurrentStore, db: DbSession):
    return ProductService.update_product(db, store.id, product_id, data)


@router.delete("/{product_id}")
def delete_product(product_id: int, store: CurrentStore, db: DbSession):
    ProductService.delete_product(db, store.id, product_id)
    return {"message": "품목이 성공적으로 삭제되었습니다."}