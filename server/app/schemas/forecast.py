"""AI 예측 결과 적재/조회 스키마 (#58)."""
from datetime import date, datetime
from typing import Annotated, Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import Quantity

# 한 번에 적재할 수 있는 최대 행 수 (예: 메뉴 30개 × 90일 = 2,700)
MAX_BULK_ITEMS = 5000
# 예측 성능 화면 그래프용 백테스트 샘플 최대 개수 (#107)
MAX_BACKTEST_SAMPLE = 60

# 지표 값: 0 이상 숫자만 ("0.1" 같은 문자열은 422). JSON 저장용이라 float 사용 (DB 수량 컬럼 아님)
Metric = Annotated[float, Field(ge=0, strict=True)]


class MetricsPeriod(BaseModel):
    """학습/검증 기간. JSON 키는 from / to."""
    model_config = ConfigDict(populate_by_name=True)

    from_: Optional[date] = Field(default=None, alias="from")
    to: Optional[date] = None


class BacktestPoint(BaseModel):
    """백테스트 그래프 점 1개: 날짜별 실제 vs 예측."""
    ds: date
    actual: Metric
    pred: Metric


class FoldMetrics(BaseModel):
    """롤링 백테스트 fold 1개의 학습/검증 오차."""
    model_config = ConfigDict(extra="allow")

    fold: int = Field(ge=1)
    train_wape: Optional[Metric] = None
    test_wape: Optional[Metric] = None
    train_mae: Optional[Metric] = None
    test_mae: Optional[Metric] = None


class ModelMetrics(BaseModel):
    """model_versions.metrics 형식 (#107). 모든 키는 선택, 정의 안 된 키(예: mape)도 그대로 저장."""
    model_config = ConfigDict(extra="allow")

    dataset: Optional[str] = Field(default=None, max_length=50, description="평가 데이터셋 (예: maven)")
    wape: Optional[Metric] = Field(default=None, description="주 지표. Σ|실제-예측| / Σ실제")
    mae: Optional[Metric] = None
    rmse: Optional[Metric] = Field(default=None, description="참고 지표")
    train_period: Optional[MetricsPeriod] = None
    test_period: Optional[MetricsPeriod] = None
    backtest_sample: Optional[List[BacktestPoint]] = Field(
        default=None, description=f"날짜별 실제/예측 (최대 {MAX_BACKTEST_SAMPLE}개)"
    )
    folds: Optional[List[FoldMetrics]] = None

    @field_validator("backtest_sample")
    @classmethod
    def check_sample_size(cls, value):
        if value is not None and len(value) > MAX_BACKTEST_SAMPLE:
            raise ValueError(f"backtest_sample 은 최대 {MAX_BACKTEST_SAMPLE}개까지 보낼 수 있습니다.")
        return value


class ModelVersionIn(BaseModel):
    name: str = Field(min_length=1, max_length=50, description="모델 종류 (예: menu_demand)")
    version: str = Field(min_length=1, max_length=50, description="버전 (예: 2026.12.01)")
    algorithm: str = Field(min_length=1, max_length=50, description="알고리즘 (예: prophet)")
    metrics: Optional[ModelMetrics] = Field(default=None, description="평가 지표 (형식은 ModelMetrics, 전부 선택)")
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


class ModelVersionResponse(BaseModel):
    """GET /model-versions 응답 1행 (#107)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    version: str
    algorithm: str
    metrics: Optional[dict[str, Any]] = None
    is_active: bool
    trained_at: Optional[datetime] = None
    created_at: datetime
