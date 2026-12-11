"""AI 모델 버전·성능 API (#107, #180) — 사장님 웹 "예측 성능" 화면용.

등록/갱신은 두 가지:
- 예측과 같이: POST /forecasts/bulk 의 model_version
- 지표만 (예측 행 없음, 예: 기준선 menu_demand_naive_lag7): POST /model-versions/ (#180)
"""
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, InternalToken
from app.schemas.forecast import ModelVersionIn, ModelVersionResponse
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


@router.post("/", response_model=ModelVersionResponse, dependencies=[InternalToken])
def register_model_version(data: ModelVersionIn, db: DbSession):
    """[내부용] 예측 행 없이 모델 버전·지표(metrics)만 등록한다 (#180).

    - 인증: `X-Internal-Token` 헤더 (`/forecasts/bulk` 와 같은 키). 서버에 키가 없으면 503, 틀리면 401
    - 같은 (name, version) 이 있으면 algorithm·metrics·trained_at 을 덮어쓴다
    - `activate=true` 면 같은 name 의 기존 활성 버전을 끄고 이 버전을 켠다
    - `forecasts` 에는 아무것도 넣지 않으므로 `GET /forecasts`·초안 생성에 영향 없음
    """
    return ForecastService.register_model_version(db, data)
