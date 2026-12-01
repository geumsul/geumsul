"""품목 API — 로그인한 사장님 매장의 품목만 다룬다."""
from typing import List, Optional

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentStore, DbSession
from app.models.enums import PRODUCT_CATEGORY_LABELS, PRODUCT_UNIT_LABELS, ProductCategory
from app.schemas.product import ProductCreate, ProductOptionsResponse, ProductResponse, ProductUpdate
from app.services.product_service import ProductService

router = APIRouter()


@router.get("/options", response_model=ProductOptionsResponse)
def get_product_options():
    """품목 등록 화면의 선택지 (단위, 카테고리). 로그인 없이 조회 가능."""
    return {
        "units": [{"value": u.value, "label": label} for u, label in PRODUCT_UNIT_LABELS.items()],
        "categories": [{"value": c.value, "label": label} for c, label in PRODUCT_CATEGORY_LABELS.items()],
    }


@router.post("/", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(data: ProductCreate, store: CurrentStore, db: DbSession):
    return ProductService.create_product(db, store.id, data)


@router.get("/", response_model=List[ProductResponse])
def get_products(
    store: CurrentStore,
    db: DbSession,
    category: Optional[ProductCategory] = Query(default=None, description="카테고리로 거르기 (예: bean)"),
    include_inactive: bool = Query(default=False, description="true 면 삭제된 품목도 포함"),
):
    return ProductService.get_products(db, store.id, category, include_inactive)


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, store: CurrentStore, db: DbSession):
    return ProductService.get_product(db, store.id, product_id)


@router.put("/{product_id}", response_model=ProductResponse)
def update_product(product_id: int, data: ProductUpdate, store: CurrentStore, db: DbSession):
    return ProductService.update_product(db, store.id, product_id, data)


@router.delete("/{product_id}")
def delete_product(product_id: int, store: CurrentStore, db: DbSession):
    """품목 삭제 (논리 삭제). 재고·판매·발주 이력은 그대로 남고, 목록·재고 화면에서만 사라진다.

    판매 중인 메뉴의 레시피에 쓰이는 품목은 409.
    """
    ProductService.delete_product(db, store.id, product_id)
    return {"message": "품목이 성공적으로 삭제되었습니다."}