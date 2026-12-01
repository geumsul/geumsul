from datetime import date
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


class SaleUploadError(BaseModel):
    row: int        # CSV 줄 번호 (1행은 헤더라서 데이터는 2행부터)
    reason: str


class SaleUploadResult(BaseModel):
    message: str
    saved: bool                     # true = 저장 + 재고 차감 완료 / false = 오류가 있어 아무것도 저장 안 함
    total_rows: int                 # 읽은 데이터 줄 수 (빈 줄 제외)
    created: int                    # 새로 저장된 (메뉴, 날짜) 건수
    updated: int                    # 기존 기록을 덮어쓴 (메뉴, 날짜) 건수
    failed: int                     # 잘못된 줄 수 (1개라도 있으면 saved=false)
    errors: List[SaleUploadError]   # 잘못된 줄 상세 (최대 100개)