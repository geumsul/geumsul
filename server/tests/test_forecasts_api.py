"""AI 예측 결과 적재/조회 API (#58)."""
from datetime import date, timedelta

import pytest

from app.core.config import settings
from app.models.forecast import Forecast, ModelVersion
from tests.conftest import TestingSession
from tests.utils import owner_with_store

TOKEN = "test-internal-token"
INTERNAL = {"X-Internal-Token": TOKEN}
TODAY = date(2026, 12, 2)


@pytest.fixture(autouse=True)
def internal_token(monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", TOKEN)


def setup_store(client, email="owner@geumsul.com"):
    headers = owner_with_store(client, email=email)
    store_id = client.get("/api/v1/stores/me", headers=headers).json()["id"]
    menus = {}
    for name in ("아메리카노", "카페라떼"):
        res = client.post("/api/v1/menus/", json={"name": name}, headers=headers)
        assert res.status_code == 201, res.text
        menus[name] = res.json()["id"]
    return headers, store_id, menus


def payload(store_id, items, version="2026.12.01", activate=True):
    return {
        "store_id": store_id,
        "model_version": {"name": "menu_demand", "version": version, "algorithm": "prophet",
                          "metrics": {"mape": 0.18}, "activate": activate},
        "items": items,
    }


def item(menu_id, day, qty=10, lower=8, upper=12, cold=False):
    return {"menu_id": menu_id, "ds": day.isoformat(), "predicted_qty": qty,
            "lower_qty": lower, "upper_qty": upper, "is_cold_start": cold}


def week(menu_id, start=TODAY, qty=10):
    return [item(menu_id, start + timedelta(days=k), qty, qty - 2, qty + 2) for k in range(7)]


# ---------- 인증 ----------

def test_bulk_requires_internal_token(client):
    _, store_id, menus = setup_store(client)
    body = payload(store_id, week(menus["아메리카노"]))

    assert client.post("/api/v1/forecasts/bulk", json=body).status_code == 401
    assert client.post("/api/v1/forecasts/bulk", json=body, headers={"X-Internal-Token": "wrong"}).status_code == 401


def test_bulk_disabled_without_server_token(client, monkeypatch):
    _, store_id, menus = setup_store(client)
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", "")

    res = client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(menus["아메리카노"])), headers=INTERNAL)
    assert res.status_code == 503


def test_owner_jwt_cannot_bulk(client):
    headers, store_id, menus = setup_store(client)
    res = client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(menus["아메리카노"])), headers=headers)
    assert res.status_code == 401


# ---------- 적재 ----------

def test_bulk_inserts_then_overwrites(client):
    headers, store_id, menus = setup_store(client)
    americano = menus["아메리카노"]

    res = client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(americano, qty=10)), headers=INTERNAL)
    assert res.status_code == 200, res.text
    first = res.json()
    assert (first["inserted"], first["updated"]) == (7, 0)

    # 같은 (메뉴, 날짜, 모델 버전) 재적재 → 덮어쓰기, 행 수 그대로
    items = week(americano, qty=20) + [item(menus["카페라떼"], TODAY, 5, 4, 6)]
    res = client.post("/api/v1/forecasts/bulk", json=payload(store_id, items), headers=INTERNAL)
    assert res.status_code == 200, res.text
    assert res.json() == {"model_version_id": first["model_version_id"], "inserted": 1, "updated": 7}

    db = TestingSession()
    try:
        assert db.query(Forecast).count() == 8
        row = db.query(Forecast).filter_by(menu_id=americano, target_date=TODAY).one()
        assert float(row.predicted_qty) == 20 and float(row.upper_qty) == 22
    finally:
        db.close()


def test_new_active_version_deactivates_old(client):
    _, store_id, menus = setup_store(client)
    americano = menus["아메리카노"]
    client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(americano), "v1"), headers=INTERNAL)
    client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(americano), "v2"), headers=INTERNAL)
    # activate=false 는 적재만 하고 활성 버전은 그대로
    client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(americano), "v3", activate=False), headers=INTERNAL)

    db = TestingSession()
    try:
        active = {v.version: v.is_active for v in db.query(ModelVersion).all()}
        assert active == {"v1": False, "v2": True, "v3": False}
        assert db.query(Forecast).count() == 21  # 버전마다 따로 저장
    finally:
        db.close()


def test_bulk_rejects_other_store_menu_with_list(client):
    _, store_id, menus = setup_store(client)
    _, _, other_menus = setup_store(client, email="other@geumsul.com")
    items = [item(menus["아메리카노"], TODAY), item(other_menus["카페라떼"], TODAY), item(99999, TODAY)]

    res = client.post("/api/v1/forecasts/bulk", json=payload(store_id, items), headers=INTERNAL)

    assert res.status_code == 400
    assert res.json()["detail"]["invalid_menu_ids"] == sorted([other_menus["카페라떼"], 99999])
    # 전체 취소: 올바른 행도 안 들어감, 모델 버전도 안 생김
    db = TestingSession()
    try:
        assert db.query(Forecast).count() == 0
        assert db.query(ModelVersion).count() == 0
    finally:
        db.close()


def test_bulk_rejects_duplicate_menu_date(client):
    _, store_id, menus = setup_store(client)
    items = [item(menus["아메리카노"], TODAY, 10), item(menus["아메리카노"], TODAY, 12, 10, 14)]

    res = client.post("/api/v1/forecasts/bulk", json=payload(store_id, items), headers=INTERNAL)

    assert res.status_code == 400
    assert res.json()["detail"]["duplicates"] == [{"menu_id": menus["아메리카노"], "ds": TODAY.isoformat()}]


def test_bulk_unknown_store_404(client):
    _, _, menus = setup_store(client)
    res = client.post("/api/v1/forecasts/bulk", json=payload(99999, [item(menus["아메리카노"], TODAY)]), headers=INTERNAL)
    assert res.status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"predicted_qty": 10, "lower_qty": 11, "upper_qty": 12},   # 하한 > 예측
        {"predicted_qty": 10, "lower_qty": 8, "upper_qty": 9},     # 상한 < 예측
        {"predicted_qty": -1, "lower_qty": None, "upper_qty": None},
        {"predicted_qty": 1.2345, "lower_qty": None, "upper_qty": None},  # 소수 넷째 자리
    ],
)
def test_bulk_validates_quantities(client, bad):
    _, store_id, menus = setup_store(client)
    body = payload(store_id, [{"menu_id": menus["아메리카노"], "ds": TODAY.isoformat(), **bad}])
    assert client.post("/api/v1/forecasts/bulk", json=body, headers=INTERNAL).status_code == 422


def test_bulk_allows_missing_interval_for_cold_start(client):
    _, store_id, menus = setup_store(client)
    body = payload(store_id, [{"menu_id": menus["아메리카노"], "ds": TODAY.isoformat(), "predicted_qty": 3, "is_cold_start": True}])
    res = client.post("/api/v1/forecasts/bulk", json=body, headers=INTERNAL)
    assert res.status_code == 200, res.text


# ---------- 조회 ----------

def test_get_forecasts_filters_and_active_only(client):
    headers, store_id, menus = setup_store(client)
    americano, latte = menus["아메리카노"], menus["카페라떼"]
    client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(americano, qty=10) + week(latte, qty=5)), headers=INTERNAL)
    # 비활성 버전 결과는 조회에서 빠짐
    client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(americano, qty=99), "old", activate=False), headers=INTERNAL)

    res = client.get(f"/api/v1/forecasts/?from={TODAY}&to={TODAY + timedelta(days=2)}", headers=headers)
    assert res.status_code == 200, res.text
    rows = res.json()
    assert len(rows) == 6
    assert {r["predicted_qty"] for r in rows} == {10, 5}
    assert rows[0]["menu_name"] == "아메리카노" and rows[0]["model_name"] == "menu_demand"
    assert [r["target_date"] for r in rows] == sorted(r["target_date"] for r in rows)

    res = client.get(f"/api/v1/forecasts/?from={TODAY}&to={TODAY + timedelta(days=6)}&menu_id={latte}", headers=headers)
    assert len(res.json()) == 7 and all(r["menu_id"] == latte for r in res.json())


def test_get_forecasts_only_my_store(client):
    _, store_id, menus = setup_store(client)
    other_headers, _, _ = setup_store(client, email="other@geumsul.com")
    client.post("/api/v1/forecasts/bulk", json=payload(store_id, week(menus["아메리카노"])), headers=INTERNAL)

    res = client.get(f"/api/v1/forecasts/?from={TODAY}&to={TODAY + timedelta(days=6)}", headers=other_headers)
    assert res.status_code == 200 and res.json() == []


def test_get_forecasts_range_validation(client):
    headers, _, _ = setup_store(client)
    assert client.get(f"/api/v1/forecasts/?from={TODAY}&to={TODAY - timedelta(days=1)}", headers=headers).status_code == 400
    assert client.get(f"/api/v1/forecasts/?from={TODAY}&to={TODAY + timedelta(days=92)}", headers=headers).status_code == 400
    assert client.get("/api/v1/forecasts/", headers=headers).status_code == 200  # 기본: 오늘부터 7일


def test_get_forecasts_requires_login(client):
    assert client.get("/api/v1/forecasts/").status_code == 401
