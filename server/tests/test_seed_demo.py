"""데모 데이터 시드 스크립트 (#74)."""
from collections import defaultdict

import pytest

from app.models.inventory import InventoryLog
from app.models.menu import Menu
from app.models.order import Order
from app.models.order_draft import OrderDraft
from app.models.product import Product
from app.models.sale import Sale
from app.models.sales_upload import SalesUpload
from app.models.supplier import Supplier
from app.services.dashboard_service import today_kst
from scripts.seed_demo import MENUS, PRODUCTS, SALES_DAYS, STORE_NAME, SeedError, main, seed_demo
from tests.conftest import TestingSession
from tests.utils import DEFAULT_PASSWORD, owner_with_store

EMAIL = "demo@orderfit.com"  # .test 같은 예약 도메인은 EmailStr 이 거부함
PASSWORD = "demo-pass-1234"


@pytest.fixture()
def db(client):
    """client fixture 가 만든 테이블을 그대로 쓰는 세션."""
    session = TestingSession()
    yield session
    session.close()


def login(client, email: str = EMAIL, password: str = PASSWORD) -> dict:
    res = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def table_counts(db) -> dict:
    models = (Supplier, Product, Menu, Sale, SalesUpload, InventoryLog, OrderDraft, Order)
    return {model.__tablename__: db.query(model).count() for model in models}


def test_seed_creates_demo_store(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    headers = login(client)

    store = client.get("/api/v1/stores/me", headers=headers).json()
    assert store["name"] == STORE_NAME

    assert len(client.get("/api/v1/suppliers/", headers=headers).json()) == 3
    products = client.get("/api/v1/products/", headers=headers).json()
    assert len(products) == len(PRODUCTS) >= 10
    assert all(p["unit_price"] and p["pack_size"] and p["supplier_id"] for p in products)
    assert {p["unit"] for p in products} == {"g", "ml", "ea"}

    menus = client.get("/api/v1/menus/", headers=headers).json()
    names = {m["name"] for m in menus}
    assert len(menus) == len(MENUS) == 8
    assert {"아메리카노 (HOT)", "아메리카노 (ICE)", "바닐라라떼 (ICE)"} <= names
    assert all(m["recipe"] for m in menus)


def test_seed_sales_are_recent_and_busier_on_weekends(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    headers = login(client)

    sales = client.get("/api/v1/sales/", headers=headers).json()
    per_day: dict[str, float] = defaultdict(float)
    for sale in sales:
        per_day[sale["sale_date"]] += sale["quantity"]

    today = today_kst()
    assert len(per_day) == SALES_DAYS
    assert max(per_day) == today.isoformat()

    from datetime import date

    weekend = [qty for day, qty in per_day.items() if date.fromisoformat(day).weekday() >= 5]
    weekday = [qty for day, qty in per_day.items() if date.fromisoformat(day).weekday() < 5]
    assert sum(weekend) / len(weekend) > sum(weekday) / len(weekday) * 1.2
    assert len(set(weekday)) > 1  # 날짜마다 다름

    uploads = client.get("/api/v1/sales/uploads", headers=headers).json()
    assert len(uploads) == 1 and uploads[0]["saved"] is True


def test_seed_stock_orders_and_dashboard(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    headers = login(client)

    inventory = client.get("/api/v1/inventory/", headers=headers).json()
    low = [row for row in inventory if row["is_low_stock"]]
    assert 0 < len(low) < len(inventory)
    targets = {p["name"]: p["target"] for p in PRODUCTS}
    assert all(row["quantity"] == targets[row["product_name"]] for row in inventory)

    # 서비스 함수를 거쳤으므로 재고 이력이 남는다
    log_types = {log["change_type"] for log in client.get("/api/v1/inventory/logs?limit=500", headers=headers).json()}
    assert {"RECEIVE", "SALE", "ADJUST"} <= log_types

    drafts = client.get("/api/v1/order-drafts/", headers=headers).json()
    assert sorted(d["status"] for d in drafts) == ["APPROVED", "PENDING"]
    pending = next(d for d in drafts if d["status"] == "PENDING")
    assert {i["product_name"] for i in pending["items"]} == {row["product_name"] for row in low}
    assert all(i["explanation"]["factors"] for i in pending["items"])
    orders = client.get("/api/v1/orders/", headers=headers).json()
    assert len(orders) == 1 and orders[0]["status"] == "ORDERED" and orders[0]["total_amount"]

    summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert summary["pending_drafts_count"] == 1
    assert summary["today_draft"]["status"] == "PENDING"
    assert len(summary["shortages"]) == len(low)
    assert summary["pending_orders_count"] == 1

    # 입고 확인 시연: ORDERED → DELIVERED 가 실제로 된다
    res = client.post(f"/api/v1/orders/{orders[0]['id']}/receive", headers=headers)
    assert res.status_code == 200, res.text


def test_seed_twice_creates_nothing_new(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    before = table_counts(db)

    report = seed_demo(db, EMAIL, PASSWORD)

    assert table_counts(db) == before
    assert sum(report.created.values()) == 0
    assert report.skipped["메뉴"] == len(MENUS)


def test_seed_rejects_wrong_password_for_existing_account(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    with pytest.raises(SeedError):
        seed_demo(db, EMAIL, "other-password-999")


def test_seed_refuses_account_with_another_store(client, db):
    owner_with_store(client, email=EMAIL)  # 다른 이름의 매장이 이미 있는 계정
    with pytest.raises(SeedError):
        seed_demo(db, EMAIL, DEFAULT_PASSWORD)
    assert db.query(Supplier).count() == 0


def test_cli_requires_credentials(monkeypatch):
    monkeypatch.delenv("DEMO_EMAIL", raising=False)
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(SystemExit):
        main([])
