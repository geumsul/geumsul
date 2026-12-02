"""AI 예측 결과 적재/조회 스키마 (#58)."""
from datetime import date, datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import Quantity

# 한 번에 적재할 수 있는 최대 행 수 (예: 메뉴 30개 × 90일 = 2,700)
MAX_BULK_ITEMS = 5000


class ModelVersionIn(BaseModel):
    name: str = Field(min_length=1, max_length=50, description="모델 종류 (예: menu_demand)")
    version: str = Field(min_length=1, max_length=50, description="버전 (예: 2026.12.01)")
    algorithm: str = Field(min_length=1, max_length=50, description="알고리즘 (예: prophet)")
    metrics: Optional[dict[str, Any]] = Field(default=None, description='평가 지표 (예: {"mape": 0.18})')
    trained_at: Optional[datetime] = None
    activate: bool = Field(default=True, description="true 면 같은 name 의 기존 활성 버전을 끄고 이 버전을 켠다")


class ForecastItemIn(BaseModel):
    menu_id: int = Field(description="서버 menus.id (해당 매장의 메뉴)")
    ds: date = Field(description="예측 대상 날짜 (Prophet 의 ds)")
    predicted_qty: Quantity = Field(ge=0)
    lower_qty: Optional[Quantity] = Field(default=None, ge=0)
    upper_qty: Optional[Quantity] = Field(default=None, ge=0)
    is_cold_start: bool = False

    @model_validator(mode="after")
    def check_interval(self):
        if self.lower_qty is not None and self.lower_qty > self.predicted_qty:
            raise ValueError("lower_qty 는 predicted_qty 보다 클 수 없습니다.")
        if self.upper_qty is not None and self.upper_qty < self.predicted_qty:
            raise ValueError("upper_qty 는 predicted_qty 보다 작을 수 없습니다.")
        return self


class ForecastBulkIn(BaseModel):
    """POST /forecasts/bulk — AI 배치가 한 매장의 예측 결과를 한 번에 적재."""
    store_id: int = Field(description="적재할 매장 (내부 API 라 바디로 받음, 팀 규칙의 예외)")
    model_version: ModelVersionIn
    items: List[ForecastItemIn] = Field(min_length=1, max_length=MAX_BULK_ITEMS)


class ForecastBulkResult(BaseModel):
    model_version_id: int
    inserted: int   # 새로 들어간 행
    updated: int    # 같은 (메뉴, 날짜, 모델 버전)이 있어서 덮어쓴 행


class ForecastResponse(BaseModel):
    """GET /forecasts 응답 1행."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_id: int
    menu_name: str
    target_date: date
    predicted_qty: Quantity
    lower_qty: Optional[Quantity] = None
    upper_qty: Optional[Quantity] = None
    is_cold_start: bool
    model_version_id: int
    model_name: str        # 모델 종류 (예: menu_demand)
    model_version: str     # 버전 (예: 2026.12.01)
    generated_at: datetime
