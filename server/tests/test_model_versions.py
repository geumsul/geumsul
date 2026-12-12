"""모델 버전·성능 조회 API + metrics 형식 검증 (#107)."""
from datetime import date, timedelta

import pytest

from app.core.config import settings
from tests.utils import auth_headers, owner_with_store

TOKEN = "test-internal-token"
INTERNAL = {"X-Internal-Token": TOKEN}
START = date(2026, 12, 2)

FULL_METRICS = {
    "dataset": "maven",
    "wape": 0.149,
    "mae": 9.367,
    "rmse": 16.725,
    "train_period": {"from": "2023-01-01", "to": "2023-06-02"},
    "test_period": {"from": "2023-06-03", "to": "2023-06-30"},
    "backtest_sample": [{"ds": "2023-06-03", "actual": 412.0, "pred": 398.5}],
    "folds": [{"fold": 1, "train_wape": 0.12, "test_wape": 0.15, "train_mae": 7.1, "test_mae": 9.0}],
}


@pytest.fixture(autouse=True)
def internal_token(monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", TOKEN)


def setup_store(client):
    headers = owner_with_store(client)
    store_id = client.get("/api/v1/stores/me", headers=headers).json()["id"]
    res = client.post("/api/v1/menus/", json={"name": "아메리카노"}, headers=headers)
    assert res.status_code == 201, res.text
    return headers, store_id, res.json()["id"]


def bulk(client, store_id, menu_id, name="menu_demand", version="2026.12.01",
         algorithm="prophet", metrics=None):
    body = {
        "store_id": store_id,
        "model_version": {"name": name, "version": version, "algorithm": algorithm, "metrics": metrics},
        "items": [{"menu_id": menu_id, "ds": START.isoformat(), "predicted_qty": 10}],
    }
    return client.post("/api/v1/forecasts/bulk", json=body, headers=INTERNAL)


def sample(n):
    return [{"ds": (START + timedelta(days=k)).isoformat(), "actual": 10, "pred": 9.5} for k in range(n)]


# ---------- metrics 저장 ----------

def test_full_metrics_saved_and_listed(client):
    headers, store_id, menu_id = setup_store(client)
    assert bulk(client, store_id, menu_id, metrics=FULL_METRICS).status_code == 200

    res = client.get("/api/v1/model-versions/", headers=headers)
    assert res.status_code == 200, res.text
    [row] = res.json()
    assert row["name"] == "menu_demand"
    assert row["version"] == "2026.12.01"
    assert row["algorithm"] == "prophet"
    assert row["is_active"] is True
    assert row["metrics"] == FULL_METRICS   # 보낸 그대로 (기간 키 from/to 유지)


def test_metrics_all_keys_optional_and_extra_keys_kept(client):
    headers, store_id, menu_id = setup_store(client)
    # 기존 #72 형식 ({"mape": ...}) 그대로 동작
    assert bulk(client, store_id, menu_id, metrics={"mape": 0.18}).status_code == 200
    assert bulk(client, store_id, menu_id, version="2026.12.02", metrics={}).status_code == 200
    assert bulk(client, store_id, menu_id, version="2026.12.03", metrics=None).status_code == 200

    rows = {r["version"]: r for r in client.get("/api/v1/model-versions/", headers=headers).json()}
    assert rows["2026.12.01"]["metrics"] == {"mape": 0.18}
    assert rows["2026.12.02"]["metrics"] == {}
    assert rows["2026.12.03"]["metrics"] is None


def test_metrics_overwritten_on_reupload(client):
    headers, store_id, menu_id = setup_store(client)
    bulk(client, store_id, menu_id, metrics={"wape": 0.3})
    bulk(client, store_id, menu_id, metrics={"wape": 0.2, "mae": 1.5})

    [row] = client.get("/api/v1/model-versions/", headers=headers).json()
    assert row["metrics"] == {"wape": 0.2, "mae": 1.5}


# ---------- metrics 검증 ----------

def test_backtest_sample_max_60(client):
    _, store_id, menu_id = setup_store(client)
    assert bulk(client, store_id, menu_id, metrics={"backtest_sample": sample(60)}).status_code == 200

    res = bulk(client, store_id, menu_id, version="2026.12.02", metrics={"backtest_sample": sample(61)})
    assert res.status_code == 422
    assert "최대 60개" in res.text


@pytest.mark.parametrize("metrics", [
    {"wape": "0.1"},                                        # 문자열 숫자
    {"wape": -0.1},                                         # 음수
    {"backtest_sample": [{"ds": "2023-06-03", "actual": 1}]},  # pred 누락
    {"folds": [{"fold": 0}]},                               # fold 는 1부터
    {"train_period": {"from": "not-a-date"}},
])
def test_invalid_metrics_422(client, metrics):
    _, store_id, menu_id = setup_store(client)
    assert bulk(client, store_id, menu_id, metrics=metrics).status_code == 422


# ---------- 조회 ----------

def test_list_filter_by_name_and_latest_first(client):
    headers, store_id, menu_id = setup_store(client)
    bulk(client, store_id, menu_id, name="menu_demand", version="2026.12.01")
    bulk(client, store_id, menu_id, name="menu_demand_lgbm_global", version="2026.12.01", algorithm="lightgbm")
    bulk(client, store_id, menu_id, name="menu_demand_lgbm_global", version="2026.12.04", algorithm="lightgbm")

    all_rows = client.get("/api/v1/model-versions/", headers=headers).json()
    assert len(all_rows) == 3

    res = client.get("/api/v1/model-versions/", params={"name": "menu_demand_lgbm_global"}, headers=headers)
    assert res.status_code == 200
    assert [(r["version"], r["is_active"]) for r in res.json()] == [("2026.12.04", True), ("2026.12.01", False)]


def test_list_empty(client):
    headers = auth_headers(client)
    res = client.get("/api/v1/model-versions/", headers=headers)
    assert res.status_code == 200
    assert res.json() == []


def test_list_requires_login(client):
    assert client.get("/api/v1/model-versions/").status_code == 401


# ---------- 지표만 등록: POST /model-versions/ (#180) ----------

BASELINE = {"name": "menu_demand_naive_lag7", "version": "2026.12.12", "algorithm": "naive"}


def register(client, headers=INTERNAL, **overrides):
    return client.post("/api/v1/model-versions/", json={**BASELINE, **overrides}, headers=headers)


def test_register_new_version(client):
    res = register(client, metrics=FULL_METRICS, trained_at="2026-12-12T01:00:00Z")
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["name"], body["version"], body["algorithm"]) == ("menu_demand_naive_lag7", "2026.12.12", "naive")
    assert body["metrics"] == FULL_METRICS
    assert body["is_active"] is True
    assert body["trained_at"].startswith("2026-12-12T01:00:00")

    headers = auth_headers(client)
    rows = client.get("/api/v1/model-versions/", params={"name": "menu_demand_naive_lag7"}, headers=headers).json()
    assert [r["id"] for r in rows] == [body["id"]]


def test_register_same_version_overwrites(client):
    first = register(client, metrics={"wape": 0.3}).json()
    second = register(client, algorithm="naive_lag7", metrics={"wape": 0.25, "mae": 2.0})
    assert second.status_code == 200, second.text
    assert second.json()["id"] == first["id"]
    assert second.json()["algorithm"] == "naive_lag7"
    assert second.json()["metrics"] == {"wape": 0.25, "mae": 2.0}

    headers = auth_headers(client)
    assert len(client.get("/api/v1/model-versions/", headers=headers).json()) == 1


def test_register_activate_turns_off_previous_and_keeps_other_names(client):
    headers, store_id, menu_id = setup_store(client)
    bulk(client, store_id, menu_id, name="menu_demand_lgbm_global", algorithm="lightgbm")
    register(client, version="2026.12.11")
    register(client, version="2026.12.12")
    register(client, version="2026.12.13", activate=False)

    rows = client.get("/api/v1/model-versions/", headers=headers).json()
    active = {(r["name"], r["version"]): r["is_active"] for r in rows}
    assert active == {
        ("menu_demand_lgbm_global", "2026.12.01"): True,   # 다른 name 은 그대로
        ("menu_demand_naive_lag7", "2026.12.11"): False,
        ("menu_demand_naive_lag7", "2026.12.12"): True,
        ("menu_demand_naive_lag7", "2026.12.13"): False,   # activate=false 는 켜지 않음
    }


def test_register_does_not_create_forecasts(client):
    from app.models.forecast import Forecast
    from tests.conftest import TestingSession

    headers, _, menu_id = setup_store(client)
    assert register(client, metrics=FULL_METRICS).status_code == 200

    with TestingSession() as db:
        assert db.query(Forecast).count() == 0
    res = client.get("/api/v1/forecasts/", params={"model_name": "menu_demand_naive_lag7"}, headers=headers)
    assert res.status_code == 200
    assert res.json() == []


def test_register_requires_internal_token(client):
    assert register(client, headers={}).status_code == 401
    assert register(client, headers={"X-Internal-Token": "wrong"}).status_code == 401
    # 사장님 로그인 토큰으로도 등록할 수 없음
    assert register(client, headers=auth_headers(client)).status_code == 401


def test_register_503_when_server_has_no_token(client, monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", "")
    assert register(client).status_code == 503


def test_register_validates_metrics(client):
    res = register(client, metrics={"backtest_sample": sample(61)})
    assert res.status_code == 422
    assert "최대 60개" in res.text
