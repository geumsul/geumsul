"""AI 모델 버전·성능 조회 API (#107) — 사장님 웹 "예측 성능" 화면용.

등록/갱신은 따로 API 를 두지 않고 POST /forecasts/bulk 의 model_version 으로 한다.
"""
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.forecast import ModelVersionResponse
from app.services.forecast_service import ForecastService

router = APIRouter()


@router.get("/", response_model=List[ModelVersionResponse])
def get_model_versions(
    user: CurrentUser,
    db: DbSession,
    name: Optional[str] = Query(default=None, description="모델 이름으로 거르기 (예: menu_demand)"),
):
    """모델 버전 목록 (metrics 포함). 최신순. 없으면 빈 목록 []."""
    return ForecastService.list_model_versions(db, name)
