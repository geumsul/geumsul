"""AI 예측 결과 API (#58) — 적재(AI 배치, 내부 키)와 조회(사장님)."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import CurrentStore, DbSession, InternalToken
from app.schemas.forecast import ForecastBulkIn, ForecastBulkResult, ForecastResponse
from app.services.forecast_service import ForecastService

router = APIRouter()


@router.post("/bulk", response_model=ForecastBulkResult, dependencies=[InternalToken])
def bulk_upsert_forecasts(data: ForecastBulkIn, db: DbSession):
    """[내부용] AI 배치가 한 매장의 예측 결과를 한 번에 적재한다.

    - 인증: `X-Internal-Token` 헤더 (서버 `.env` 의 `INTERNAL_API_TOKEN`). 서버에 키가 없으면 503, 틀리면 401
    - `menu_id` 는 서버 `menus.id` 이고 `store_id` 매장의 메뉴여야 함. 아니면 400 + `invalid_menu_ids`
    - 같은 (메뉴, 날짜, 모델 버전) 이 이미 있으면 덮어쓴다 (중복 행 없음)
    - `model_version.activate=true` 면 같은 name 의 기존 활성 버전을 끄고 이 버전을 켠다
    - 하나라도 실패하면 전체 취소
    """
    return ForecastService.bulk_upsert(db, data)


@router.get("/", response_model=List[ForecastResponse])
def get_forecasts(
    store: CurrentStore,
    db: DbSession,
    date_from: Optional[date] = Query(default=None, alias="from", description="시작일 (기본: 오늘)"),
    date_to: Optional[date] = Query(default=None, alias="to", description="종료일 (기본: 시작일 + 6일)"),
    menu_id: Optional[int] = Query(default=None, description="메뉴 하나만 보기"),
    model_name: Optional[str] = Query(
        default=None, description="모델 하나만 보기 (예: menu_demand_lgbm_global). 없으면 활성 모델 전체"
    ),
):
    """내 매장의 예측 (활성 모델 버전만). 날짜·메뉴 순. 기간은 최대 92일."""
    return ForecastService.get_forecasts(db, store.id, date_from, date_to, menu_id, model_name)
