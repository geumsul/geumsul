"""PR #76 리뷰 반영 (#65): 품목 null 수정 422, 초안 재생성 시 수정 이력 보존."""
from datetime import timedelta
from decimal import Decimal

from app.models.forecast import Forecast, ModelVersion
from app.models.order_draft_item_log import OrderDraftItemLog
from app.services.dashboard_service import today_kst
from tests.conftest import TestingSession
from tests.utils import owner_with_store

PRODUCTS_URL = "/api/v1/products/"


# ---------- 리뷰 3번: NOT NULL 컬럼에 null → 422 ----------

def test_product_update_rejects_null_for_not_null_columns(client):
    headers = owner_with_store(client)
    pid = client.post(PRODUCTS_URL, json={"name": "원두", "order_cycle_days": 3}, headers=headers).json()["id"]

    for body in ({"order_cycle_days": None}, {"name": None}):
        res = client.put(f"{PRODUCTS_URL}{pid}", json=body, headers=headers)
        assert res.status_code == 422, body

    product = client.get(f"{PRODUCTS_URL}{pid}", headers=headers).json()
    assert product["name"] == "원두" and product["order_cycle_days"] == 3


def test_product_update_without_field_keeps_value(client):
    """필드를 아예 안 보내면 그대로 유지된다 (null 검증에 걸리지 않음)."""
    headers = owner_with_store(client)
    pid = client.post(PRODUCTS_URL, json={"name": "원두", "order_cycle_days": 3}, headers=headers).json()["id"]

    res = client.put(f"{PRODUCTS_URL}{pid}", json={"safety_stock": 10}, headers=headers)
    assert res.status_code == 200 and res.json()["order_cycle_days"] == 3


def test_nullable_fields_can_still_be_cleared(client):
    headers = owner_with_store(client)
    pid = client.post(PRODUCTS_URL, json={"name": "원두", "unit_price": 1000}, headers=headers).json()["id"]

    res = client.put(f"{PRODUCTS_URL}{pid}", json={"unit_price": None}, headers=headers)
    assert res.status_code == 200 and res.json()["unit_price"] is None


# ---------- 리뷰 5번: 초안 재생성으로 품목이 빠져도 수정 이력은 남음 ----------

def _forecast(store_id, menu_id, qty):
    db = TestingSession()
    try:
        mv = ModelVersion(name="menu_demand", version="v1", algorithm="prophet", is_active=True)
        db.add(mv)
        db.flush()
        db.add(Forecast(
            store_id=store_id, menu_id=menu_id, model_version_id=mv.id,
            target_date=today_kst(), predicted_qty=Decimal(str(qty)),
        ))
        db.commit()
    finally:
        db.close()


def test_regenerate_keeps_adjust_history_of_removed_item(client):
    headers = owner_with_store(client)
    store_id = client.get("/api/v1/stores/me", headers=headers).json()["id"]
    bean = client.post(PRODUCTS_URL, json={"name": "원두", "unit": "g"}, headers=headers).json()["id"]
    menu = client.post(
        "/api/v1/menus/", json={"name": "아메리카노", "recipe": [{"product_id": bean, "quantity": 18}]}, headers=headers
    ).json()["id"]
    _forecast(store_id, menu, 10)

    draft = client.post("/api/v1/order-drafts/generate", headers=headers).json()["draft"]
    item_id = draft["items"][0]["id"]
    client.patch(f"/api/v1/order-drafts/{draft['id']}/items/{item_id}", json={"adjusted_quantity": 500}, headers=headers)
    assert len(client.get(f"/api/v1/order-drafts/{draft['id']}/history", headers=headers).json()) == 1

    # 재고가 넉넉해져서 재생성하면 원두가 초안에서 빠진다
    client.post("/api/v1/inventory/receive", json={"product_id": bean, "amount": 10000}, headers=headers)
    again = client.post("/api/v1/order-drafts/generate", headers=headers).json()["draft"]
    assert again["id"] == draft["id"] and again["items"] == []

    # 수정 이력은 그대로 (item_id 만 null)
    logs = client.get(f"/api/v1/order-drafts/{draft['id']}/history", headers=headers).json()
    assert len(logs) == 1
    assert logs[0]["item_id"] is None
    assert logs[0]["product_id"] == bean and logs[0]["after_quantity"] == 500

    db = TestingSession()
    try:
        assert db.query(OrderDraftItemLog).count() == 1
    finally:
        db.close()