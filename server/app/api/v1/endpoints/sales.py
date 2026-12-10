"""판매 데이터 API — 로그인한 사장님 매장의 판매 기록만 다룬다.

예외: GET /sales/daily 는 AI 배치용 내부 API (X-Internal-Token, store_id 를 직접 받음, #149).
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status

from app.api.deps import CurrentStore, DbSession, InternalToken
from app.schemas.sale import (
    DailySaleResponse,
    SaleResponse,
    SalesUploadHistory,
    SalesUploadPreview,
    SaleUploadResult,
)
from app.services.sale_service import SaleService

router = APIRouter()

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5MB


def _read_upload(file: UploadFile) -> tuple[str, str | None]:
    """업로드 파일 → (CSV 텍스트, 시트 이름). 형식(.csv/.xlsx)·크기(5MB) 검사는 업로드·미리보기 공통."""
    content = file.file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="파일 크기는 5MB 이하여야 합니다.")
    return SaleService.read_upload_file(file.filename, content)


@router.post("/upload", response_model=SaleUploadResult)
def upload_sales_csv(
    store: CurrentStore,
    db: DbSession,
    file: UploadFile = File(...),
    date_column: Optional[str] = Form(default=None, description="판매일자 열 이름 (없으면 자동)"),
    menu_column: Optional[str] = Form(default=None, description="메뉴명 열 이름 (없으면 자동)"),
    quantity_column: Optional[str] = Form(default=None, description="판매수량 열 이름 (없으면 자동)"),
):
    """메뉴 판매 CSV·엑셀(.xlsx) 업로드 → 판매 저장 + 레시피대로 재료 재고 차감.

    - 파일: `.csv` 또는 `.xlsx`(첫 시트만, #173), 5MB 이하
    - 필수 컬럼: sale_date(판매일자), menu_name(메뉴명), quantity(판매수량)
    - 선택 컬럼: revenue(판매금액). 없거나 비어 있으면 메뉴 가격 × 수량
    - 열 지정(선택, #173): `date_column`, `menu_column`, `quantity_column` 에 파일의 열 이름.
      보낸 필드만 그 열을 쓰고, 안 보낸 필드는 위 이름으로 자동. 지정한 열이 없거나 같은 열을 두 번 지정하면 400
    - 예시:
        판매일자,메뉴명,판매수량,판매금액
        2026-11-30,아메리카노,42,189000
    - 파일 안에 같은 (메뉴, 날짜)가 여러 줄이면 합산
    - 이미 저장된 (메뉴, 날짜)는 이번 값으로 덮어쓰고, 재고는 **차이만큼만** 반영 (재업로드해도 두 번 차감 X)
    - 없는 메뉴·잘못된 줄이 하나라도 있으면 아무것도 저장하지 않음
      (saved=false, failures 에 줄 번호·원래 내용·이유·고치는 법. 엑셀은 시트 행 번호)
    - 재고가 모자란 재료가 있으면 400, 아무것도 저장하지 않음
    - 응답의 id 는 업로드 이력 id (GET /sales/uploads 에 같은 값이 나옴)
    """
    text, _ = _read_upload(file)
    columns = SaleService.column_overrides(date_column, menu_column, quantity_column)
    return SaleService.process_csv_upload(db, store.id, file.filename, text, columns)


@router.post("/upload/preview", response_model=SalesUploadPreview)
def preview_sales_upload(store: CurrentStore, file: UploadFile = File(...)):
    """업로드 전 미리보기 (#173): 열 이름 + 앞 5줄 + 자동으로 찾은 열(`suggested`). **저장·업로드 이력 없음**.

    - 파일 검사는 업로드와 같음 (`.csv`/`.xlsx`, 5MB, 헤더 없으면 400)
    - `rows` 값은 전부 문자열, 엑셀 날짜 셀은 YYYY-MM-DD
    - `suggested` 는 열 고르기 기본값. 못 찾은 항목은 null
    """
    text, sheet_name = _read_upload(file)
    return SaleService.preview(file.filename, text, sheet_name)


@router.get("/uploads", response_model=List[SalesUploadHistory])
def get_upload_history(
    store: CurrentStore,
    db: DbSession,
    limit: int = Query(default=20, ge=1, le=100, description="가져올 개수 (최신순)"),
):
    """판매 CSV 업로드 이력 (최신순). 저장하지 않은 업로드(saved=false)도 포함."""
    return SaleService.get_uploads(db, store.id, limit)


@router.get("/", response_model=List[SaleResponse])
def get_sales(
    store: CurrentStore,
    db: DbSession,
    from_date: Optional[date] = Query(default=None, alias="from", description="시작일 (YYYY-MM-DD)"),
    to_date: Optional[date] = Query(default=None, alias="to", description="종료일 (YYYY-MM-DD)"),
    menu_id: Optional[int] = Query(default=None, description="메뉴 id"),
):
    """기간·메뉴별 판매 조회. 예: /sales?from=2026-11-01&to=2026-11-07&menu_id=3"""
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="시작일이 종료일보다 늦습니다.")
    return SaleService.get_sales(db, store.id, from_date, to_date, menu_id)


@router.get("/daily", response_model=List[DailySaleResponse], dependencies=[InternalToken])
def get_daily_sales(
    db: DbSession,
    store_id: int = Query(description="매장 id"),
    from_date: date = Query(alias="from", description="시작일 YYYY-MM-DD (포함)"),
    to_date: date = Query(alias="to", description="종료일 YYYY-MM-DD (포함)"),
):
    """[내부용] AI 배치가 학습에 쓸 일별·메뉴별 판매 수량 합계 (#149).

    - 인증: `X-Internal-Token` 헤더 (서버 `.env` 의 `INTERNAL_API_TOKEN`). 서버에 키가 없으면 503, 틀리면 401
    - 사장님 로그인이 아니라 내부 키로 호출하므로 `store_id` 를 직접 받는다. 없는 매장이면 404
    - from > to 면 400
    - 판매가 없는 날은 행이 없다. 판매 중지된 메뉴의 과거 판매도 포함
    """
    if from_date > to_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="시작일이 종료일보다 늦습니다.")
    return SaleService.get_daily_totals(db, store_id, from_date, to_date)


@router.delete("/{sale_id}")
def delete_sale(sale_id: int, store: CurrentStore, db: DbSession):
    """판매 기록 삭제. 메뉴 판매였으면 차감했던 재료 재고를 되돌린다."""
    SaleService.delete_sale(db, store.id, sale_id)
    return {"message": "판매 기록이 삭제되었습니다."}