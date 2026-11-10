"""거래처 API — 로그인한 사장님 매장의 거래처만 다룬다."""
from typing import List

from fastapi import APIRouter, status

from app.api.deps import CurrentStore, DbSession
from app.schemas.supplier import SupplierCreate, SupplierResponse, SupplierUpdate
from app.services.supplier_service import SupplierService

router = APIRouter()


@router.post("/", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(data: SupplierCreate, store: CurrentStore, db: DbSession):
    return SupplierService.create_supplier(db, store.id, data)


@router.get("/", response_model=List[SupplierResponse])
def get_suppliers(store: CurrentStore, db: DbSession):
    return SupplierService.get_suppliers(db, store.id)


@router.get("/{supplier_id}", response_model=SupplierResponse)
def get_supplier(supplier_id: int, store: CurrentStore, db: DbSession):
    return SupplierService.get_supplier(db, store.id, supplier_id)


@router.put("/{supplier_id}", response_model=SupplierResponse)
def update_supplier(supplier_id: int, data: SupplierUpdate, store: CurrentStore, db: DbSession):
    return SupplierService.update_supplier(db, store.id, supplier_id, data)


@router.delete("/{supplier_id}")
def delete_supplier(supplier_id: int, store: CurrentStore, db: DbSession):
    """거래처 삭제. 이 거래처를 쓰던 품목은 거래처 미지정(null)으로 바뀐다."""
    SupplierService.delete_supplier(db, store.id, supplier_id)
    return {"message": "거래처가 삭제되었습니다."}