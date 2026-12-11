from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from app.schemas.common import Quantity


class SaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    menu_id: Optional[int] = None      # 메뉴 기준 판매 (#29 이후 업로드는 항상 있음)
    product_id: Optional[int] = None   # 카페 전환 전 품목 기준 옛 데이터만 있음
    sale_date: date
    quantity: Quantity
    revenue: int


class DailySaleResponse(BaseModel):
    """[내부용] AI 배치 학습용 일별 메뉴 판매 합계 (#149). 판매가 없는 날은 행이 없다."""
    store_id: int
    menu_id: int
    menu_name: str     # 메뉴 이름 (데모 매장은 메뉴 = 아티제 소분류)
    sale_date: date
    quantity: Quantity  # 그 날 그 메뉴 판매 수량 합계


class SaleUploadFailure(BaseModel):
    row: int        # CSV 줄 번호 (1행은 헤더라서 데이터는 2행부터)
    content: str    # 그 줄의 원래 내용 (예: "2026-11-30,아메리카노,abc,4500")
    reason: str     # 무엇이 잘못됐는지
    hint: str       # 어떻게 고치면 되는지


class SalesUploadHistory(BaseModel):
    """업로드 이력 1건 (GET /sales/uploads)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    file_name: str
    uploaded_at: datetime
    saved: bool      # true = 저장 + 재고 차감 완료 / false = 잘못된 줄이 있어 아무것도 저장 안 함
    total: int       # 데이터 줄 수 (빈 줄 제외)
    success: int     # 저장된 줄 수
    failed: int      # 잘못된 줄 수


class SalesUploadSuggestedColumns(BaseModel):
    """자동으로 찾은 열 이름 (못 찾으면 null). 화면에서 열 고르기 기본값 (#173)."""
    date_column: Optional[str] = None
    menu_column: Optional[str] = None
    quantity_column: Optional[str] = None


class SalesUploadPreview(BaseModel):
    """POST /sales/upload/preview 응답. 저장하지 않음 (#173)."""
    file_name: str
    sheet_name: Optional[str] = None       # xlsx 첫 시트 이름, CSV 는 null
    columns: List[str]                     # 첫 줄(헤더) 그대로, 순서 유지
    rows: List[List[str]]                  # 앞 5줄, 값은 전부 문자열 (엑셀 날짜는 YYYY-MM-DD)
    total_rows: int                        # 빈 줄 뺀 데이터 줄 수
    suggested: SalesUploadSuggestedColumns


class UnmatchedMenu(BaseModel):
    """업로드에서 못 찾은 메뉴 이름 (#174). POST /menu-aliases/suggest 로 추천받아 연결한다."""
    name: str           # 파일에 적힌 메뉴 이름 그대로
    rows: List[int]     # 그 이름이 나온 줄 번호들 (최대 100개)
    quantity: Quantity  # 그 이름의 판매수량 합


class StockShortageWarning(BaseModel):
    """판매 차감 때 기록상 재고가 모자랐던 재료 (#185). 판매는 저장했고 이 재료 재고는 0으로 맞췄다."""
    product_id: int
    product_name: str
    unit: Optional[str] = None  # 품목 단위 (g, ml, ea ...)
    recorded_stock: Quantity    # 차감 전 기록상 재고
    required: Quantity          # 이번 판매로 필요한 양
    shortage: Quantity          # 모자란 양 = 필요량 − 기록상 재고


class SaleUploadResult(SalesUploadHistory):
    """POST /sales/upload 응답 = 업로드 이력 + 상세."""
    message: str
    created: int                       # 새로 저장된 (메뉴, 날짜) 건수
    updated: int                       # 기존 기록을 덮어쓴 (메뉴, 날짜) 건수
    failures: List[SaleUploadFailure]  # 잘못된 줄 상세 (최대 100개)
    unmatched: List[UnmatchedMenu] = []  # 못 찾은 메뉴 이름 목록 (#174, 없으면 [])
    warnings: List[StockShortageWarning] = []  # 재고 기록이 모자랐던 재료 (#185, 없으면 [])