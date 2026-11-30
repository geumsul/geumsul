from datetime import date
from typing import List

from pydantic import BaseModel, ConfigDict

from app.schemas.common import Quantity


class SaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    product_id: int
    sale_date: date
    quantity: Quantity
    revenue: int


class SaleUploadError(BaseModel):
    row: int        # CSV 줄 번호 (1행은 헤더라서 데이터는 2행부터)
    reason: str


class SaleUploadResult(BaseModel):
    message: str
    total_rows: int                 # 읽은 데이터 줄 수 (빈 줄 제외)
    created: int                    # 새로 저장된 (품목, 날짜) 건수
    updated: int                    # 기존 기록을 덮어쓴 (품목, 날짜) 건수
    failed: int                     # 저장하지 못한 줄 수
    errors: List[SaleUploadError]   # 실패한 줄 상세 (최대 100개)