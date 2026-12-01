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


class SaleUploadResult(SalesUploadHistory):
    """POST /sales/upload 응답 = 업로드 이력 + 상세."""
    message: str
    created: int                       # 새로 저장된 (메뉴, 날짜) 건수
    updated: int                       # 기존 기록을 덮어쓴 (메뉴, 날짜) 건수
    failures: List[SaleUploadFailure]  # 잘못된 줄 상세 (최대 100개)