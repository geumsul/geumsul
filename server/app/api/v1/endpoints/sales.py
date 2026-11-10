"""판매 데이터 API — 로그인한 사장님 매장의 판매 기록만 다룬다."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status

from app.api.deps import CurrentStore, DbSession
from app.schemas.sale import SaleResponse, SaleUploadResult
from app.services.sale_service import SaleService

router = APIRouter()

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5MB


@router.post("/upload", response_model=SaleUploadResult)
def upload_sales_csv(store: CurrentStore, db: DbSession, file: UploadFile = File(...)):
    """판매 CSV 업로드.

    - 필수 컬럼: product_id, sale_date(YYYY-MM-DD), quantity, revenue
    - 파일 안에 같은 (품목, 날짜)가 여러 줄이면 합산
    - 이미 저장된 (품목, 날짜)는 이번 파일 값으로 덮어씀 (재업로드해도 두 배가 되지 않음)
    - 잘못된 줄은 건너뛰고 응답의 errors 에 줄 번호와 이유를 알려줌
    """
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV 파일만 업로드 가능합니다.")

    content = file.file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="파일 크기는 5MB 이하여야 합니다.")

    text = SaleService.decode_csv(content)
    return SaleService.process_csv_upload(db, store.id, text)


@router.get("/", response_model=List[SaleResponse])
def get_sales(
    store: CurrentStore,
    db: DbSession,
    from_date: Optional[date] = Query(default=None, alias="from", description="시작일 (YYYY-MM-DD)"),
    to_date: Optional[date] = Query(default=None, alias="to", description="종료일 (YYYY-MM-DD)"),
    product_id: Optional[int] = Query(default=None, description="품목 id"),
):
    """기간·품목별 판매 조회. 예: /sales?from=2026-11-01&to=2026-11-07&product_id=3"""
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="시작일이 종료일보다 늦습니다.")
    return SaleService.get_sales(db, store.id, from_date, to_date, product_id)


@router.delete("/{sale_id}")
def delete_sale(sale_id: int, store: CurrentStore, db: DbSession):
    SaleService.delete_sale(db, store.id, sale_id)
    return {"message": "판매 기록이 삭제되었습니다."}