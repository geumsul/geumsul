"""#65 스키마 준비: 발주주기, 거래처 FK, 초안 계산 근거·explanation, 초안 1개 → 발주 여러 건 허용."""
import pytest
from sqlalchemy.exc import IntegrityError

from app.models.order import Order
from app.models.product import Product
from tests.conftest import TestingSession
from tests.utils import owner_with_store

PRODUCTS_URL = "/api/v1/products/"


def my_store_id(client, headers) -> int:
    return client.get("/api/v1/stores/me", headers=headers).json()["id"]


# ---------- products.order_cycle_days ----------

def test_order_cycle_days_default_and_update(client):
    headers = owner_with_store(client)
    body = client.post(PRODUCTS_URL, json={"name": "원두", "unit": "g"}, headers=headers).json()
    assert body["order_cycle_days"] == 1

    res = client.put(f"{PRODUCTS_URL}{body['id']}", json={"order_cycle_days": 3}, headers=headers)
    assert res.status_code == 200 and res.json()["order_cycle_days"] == 3


def test_order_cycle_days_validation(client):
    headers = owner_with_store(client)
    for bad in (0, -1, 366, 1.5):
        res = client.post(PRODUCTS_URL, json={"name": "원두", "order_cycle_days": bad}, headers=headers)
        assert res.status_code == 422, bad


# ---------- products.supplier_id FK ----------

def test_supplier_fk_rejects_unknown_supplier_at_db_level(client):
    headers = owner_with_store(client)
    store_id = my_store_id(client, headers)

    db = TestingSession()
    try:
        db.add(Product(store_id=store_id, name="원두", supplier_id=99999))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_deleting_supplier_unlinks_products(client):
    headers = owner_with_store(client)
    supplier_id = client.post("/api/v1/suppliers/", json={"name": "커피상사"}, headers=headers).json()["id"]
    pid = client.post(PRODUCTS_URL, json={"name": "원두", "supplier_id": supplier_id}, headers=headers).json()["id"]

    assert client.delete(f"/api/v1/suppliers/{supplier_id}", headers=headers).status_code == 200
    assert client.get(f"{PRODUCTS_URL}{pid}", headers=headers).json()["supplier_id"] is None


# ---------- order_draft_items 근거 컬럼 ----------

def test_draft_item_has_basis_fields_and_explanation(client):
    headers = owner_with_store(client)
    client.post(PRODUCTS_URL, json={"name": "원두", "unit": "g"}, headers=headers)
    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]

    item = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["items"][0]
    assert "predict_reason" not in item
    for key in ("forecast_qty", "current_stock", "incoming_qty", "safety_stock"):
        assert key in item and item[key] is None  # 더미 초안은 계산 근거가 없음
    assert item["explanation"]["cold_start"] is False
    assert item["explanation"]["factors"][0]["feature"] == "dummy"


# ---------- orders.draft_id unique 제거 ----------

def test_one_draft_can_have_several_orders(client):
    headers = owner_with_store(client)
    store_id = my_store_id(client, headers)
    client.post(PRODUCTS_URL, json={"name": "원두"}, headers=headers)
    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]

    db = TestingSession()
    try:
        db.add_all([
            Order(store_id=store_id, draft_id=draft_id, status="ORDERED"),
            Order(store_id=store_id, draft_id=draft_id, status="ORDERED"),
        ])
        db.commit()  # unique 였다면 IntegrityError
        assert db.query(Order).filter(Order.draft_id == draft_id).count() == 2
    finally:
        db.close()