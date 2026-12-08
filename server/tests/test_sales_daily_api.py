"""AI 배치용 일별 판매 조회 API (#149): GET /sales/daily (X-Internal-Token)."""
from datetime import date

import pytest

from app.core.config import settings
from app.models.sale import Sale
from tests.conftest import TestingSession
from tests.utils import owner_with_store

URL = "/api/v1/sales/daily"
TOKEN = "test-internal-token"
INTERNAL = {"X-Internal-Token": TOKEN}


@pytest.fixture(autouse=True)
def internal_token(monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", TOKEN)


def setup_store(client, email="owner@geumsul.com", menus=("에스프레소 음료", "브레드")):
    """매장 + 레시피 없는 메뉴들. (헤더, store_id, {메뉴명: id})"""
    headers = owner_with_store(client, email=email)
    store_id = client.get("/api/v1/stores/me", headers=headers).json()["id"]
    ids = {}
    for name in menus:
        res = client.post("/api/v1/menus/", json={"name": name, "price": 5000}, headers=headers)
        assert res.status_code == 201, res.text
        ids[name] = res.json()["id"]
    return headers, store_id, ids


def upload(client, headers, rows: str):
    content = ("sale_date,menu_name,quantity,revenue\n" + rows).encode("utf-8")
    res = client.post("/api/v1/sales/upload", files={"file": ("sales.csv", content, "text/csv")}, headers=headers)
    assert res.status_code == 200, res.text


def get_daily(client, store_id, date_from="2026-12-01", date_to="2026-12-07", headers=INTERNAL):
    return client.get(URL, params={"store_id": store_id, "from": date_from, "to": date_to}, headers=headers)


# ---------- 인증 ----------

def test_requires_internal_token(client):
    _, store_id, _ = setup_store(client)

    assert get_daily(client, store_id, headers={}).status_code == 401
    assert get_daily(client, store_id, headers={"X-Internal-Token": "wrong"}).status_code == 401


def test_disabled_without_server_token(client, monkeypatch):
    _, store_id, _ = setup_store(client)
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", "")

    assert get_daily(client, store_id).status_code == 503


def test_owner_login_token_is_not_enough(client):
    """사장님 JWT 로는 못 부른다 (내부 키 전용)."""
    headers, store_id, _ = setup_store(client)

    assert get_daily(client, store_id, headers=headers).status_code == 401


# ---------- 조회 ----------

def test_daily_totals_by_menu_and_date(client):
    headers, store_id, ids = setup_store(client)
    upload(client, headers, (
        "2026-11-30,에스프레소 음료,99,495000\n"   # 기간 밖 (전날)
        "2026-12-01,에스프레소 음료,40,200000\n"
        "2026-12-01,에스프레소 음료,2,10000\n"     # 같은 메뉴·날짜는 합산
        "2026-12-01,브레드,12.5,62500\n"
        "2026-12-07,브레드,8,40000\n"              # 종료일 포함
        "2026-12-08,브레드,77,385000\n"            # 기간 밖 (다음 날)
    ))

    res = get_daily(client, store_id)

    assert res.status_code == 200, res.text
    assert res.json() == [
        {"store_id": store_id, "menu_id": ids["브레드"], "menu_name": "브레드", "sale_date": "2026-12-01", "quantity": 12.5},
        {"store_id": store_id, "menu_id": ids["에스프레소 음료"], "menu_name": "에스프레소 음료", "sale_date": "2026-12-01", "quantity": 42.0},
        {"store_id": store_id, "menu_id": ids["브레드"], "menu_name": "브레드", "sale_date": "2026-12-07", "quantity": 8.0},
    ]


def test_only_requested_store(client):
    headers_a, store_a, _ = setup_store(client, email="a@geumsul.com")
    headers_b, store_b, _ = setup_store(client, email="b@geumsul.com")
    upload(client, headers_a, "2026-12-01,브레드,10,50000\n")
    upload(client, headers_b, "2026-12-01,브레드,20,100000\n")

    rows = get_daily(client, store_a).json()

    assert [(r["store_id"], r["quantity"]) for r in rows] == [(store_a, 10.0)]


def test_includes_inactive_menu_and_skips_old_product_sales(client):
    headers, store_id, ids = setup_store(client)
    upload(client, headers, "2026-12-02,브레드,5,25000\n")
    assert client.delete(f"/api/v1/menus/{ids['브레드']}", headers=headers).status_code == 200  # 판매 중지
    with TestingSession() as db:  # 카페 전환 전 품목 기준 옛 판매 (menu_id 없음)
        db.add(Sale(store_id=store_id, menu_id=None, sale_date=date(2026, 12, 2), quantity=3, revenue=0))
        db.commit()

    rows = get_daily(client, store_id).json()

    assert [(r["menu_name"], r["quantity"]) for r in rows] == [("브레드", 5.0)]


def test_no_sales_returns_empty_list(client):
    _, store_id, _ = setup_store(client)

    res = get_daily(client, store_id)

    assert res.status_code == 200
    assert res.json() == []


# ---------- 입력 오류 ----------

def test_unknown_store_404(client):
    setup_store(client)

    assert get_daily(client, 9999).status_code == 404


def test_from_after_to_400(client):
    _, store_id, _ = setup_store(client)

    assert get_daily(client, store_id, date_from="2026-12-07", date_to="2026-12-01").status_code == 400


def test_required_params_422(client):
    _, store_id, _ = setup_store(client)

    assert client.get(URL, params={"store_id": store_id, "from": "2026-12-01"}, headers=INTERNAL).status_code == 422
    assert client.get(URL, params={"from": "2026-12-01", "to": "2026-12-07"}, headers=INTERNAL).status_code == 422
    assert client.get(URL, params={"store_id": store_id, "from": "12/01", "to": "2026-12-07"}, headers=INTERNAL).status_code == 422
