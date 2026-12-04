"""초안 생성 예측 모델 지정 (#117): DRAFT_MODEL_NAME, GET /forecasts?model_name=."""
import pytest

from app.core.config import settings
from app.models.forecast import ModelVersion
from app.services.dashboard_service import today_kst
from tests.conftest import TestingSession
from tests.test_draft_generate import add_forecasts, generate, setup_bean, store_id_of
from tests.utils import owner_with_store

LGBM = "menu_demand_lgbm_global"
PROPHET = "menu_demand"
# 아메리카노 = 원두 18g, 기간 3일 → forecast_qty = 3일 예측 합 × 18
LGBM_DAYS = {0: 10, 1: 20, 2: 30}       # 합 60 → 1080
PROPHET_DAYS = {0: 100, 1: 100, 2: 100}  # 합 300 → 5400


@pytest.fixture(autouse=True)
def draft_model(monkeypatch):
    monkeypatch.setattr(settings, "DRAFT_MODEL_NAME", LGBM)


def active_model(name: str, algorithm: str) -> int:
    with TestingSession() as db:
        mv = ModelVersion(name=name, version="2026.12.04", algorithm=algorithm, is_active=True)
        db.add(mv)
        db.commit()
        return mv.id


def forecast_qty(client, headers):
    return generate(client, headers)["draft"]["items"][0]["forecast_qty"]


def test_designated_model_used_even_if_other_model_is_newer(client):
    """LightGBM 적재 뒤 Prophet 을 적재해 Prophet 의 id 가 더 커도 초안은 LightGBM."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    lgbm = active_model(LGBM, "lightgbm")
    prophet = active_model(PROPHET, "prophet")
    assert prophet > lgbm
    add_forecasts(store_id, americano, lgbm, LGBM_DAYS)
    add_forecasts(store_id, americano, prophet, PROPHET_DAYS)

    assert forecast_qty(client, headers) == 1080


def test_setting_switches_model(client, monkeypatch):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    prophet = active_model(PROPHET, "prophet")
    lgbm = active_model(LGBM, "lightgbm")
    add_forecasts(store_id, americano, prophet, PROPHET_DAYS)
    add_forecasts(store_id, americano, lgbm, LGBM_DAYS)

    monkeypatch.setattr(settings, "DRAFT_MODEL_NAME", PROPHET)
    assert forecast_qty(client, headers) == 5400


def test_fallback_when_designated_model_missing(client):
    """지정 모델 예측이 없으면 지금처럼 활성 모델 전체(id 큰 쪽)."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    add_forecasts(store_id, americano, active_model(PROPHET, "prophet"), PROPHET_DAYS)

    assert forecast_qty(client, headers) == 5400


def test_fallback_when_designated_model_has_no_forecast_for_store(client):
    """지정 모델이 다른 매장에만 예측이 있으면 이 매장은 대체 모델 사용."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    active_model(LGBM, "lightgbm")  # 활성 버전은 있지만 이 매장 예측은 없음
    add_forecasts(store_id, americano, active_model(PROPHET, "prophet"), PROPHET_DAYS)

    assert forecast_qty(client, headers) == 5400


def test_inactive_designated_model_is_ignored(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    with TestingSession() as db:
        old = ModelVersion(name=LGBM, version="old", algorithm="lightgbm", is_active=False)
        db.add(old)
        db.commit()
        old_id = old.id
    add_forecasts(store_id, americano, old_id, {0: 999})
    add_forecasts(store_id, americano, active_model(PROPHET, "prophet"), PROPHET_DAYS)

    assert forecast_qty(client, headers) == 5400


def test_get_forecasts_model_name_filter(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    add_forecasts(store_id, americano, active_model(LGBM, "lightgbm"), LGBM_DAYS)
    add_forecasts(store_id, americano, active_model(PROPHET, "prophet"), PROPHET_DAYS)
    params = {"from": today_kst().isoformat()}

    both = client.get("/api/v1/forecasts/", params=params, headers=headers).json()
    assert {r["model_name"] for r in both} == {LGBM, PROPHET}

    only = client.get("/api/v1/forecasts/", params={**params, "model_name": LGBM}, headers=headers).json()
    assert {r["model_name"] for r in only} == {LGBM}
    assert [r["predicted_qty"] for r in only] == [10, 20, 30]

    none = client.get("/api/v1/forecasts/", params={**params, "model_name": "unknown"}, headers=headers).json()
    assert none == []
