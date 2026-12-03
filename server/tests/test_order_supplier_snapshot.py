"""발주 시점 거래처 저장 (#80).

승인할 때 발주에 거래처 id·이름을 저장하고, 조회는 저장값을 쓴다.
→ 나중에 품목의 거래처를 바꾸거나 거래처 이름을 바꾸거나 삭제해도 과거 발주 표시는 그대로.
"""
from decimal import Decimal

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft, OrderDraftItem
from tests.conftest import TestingSession
from tests.utils import owner_with_store


def store_id_of(client, headers) -> int:
    return client.get("/api/v1/stores/me", headers=headers).json()["id"]


def create_supplier(client, headers, name) -> int:
    res = client.post("/api/v1/suppliers/", json={"name": name}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def create_product(client, headers, name, supplier_id=None, unit="g") -> int:
    res = client.post("/api/v1/products/", json={"name": name, "unit": unit, "supplier_id": supplier_id}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def make_draft(store_id, quantities: dict[int, float]) -> int:
    """{product_id: 추천 수량} 으로 PENDING 초안을 바로 만든다."""
    db = TestingSession()
    try:
        draft = OrderDraft(store_id=store_id, status="PENDING")
        draft.items = [
            OrderDraftItem(product_id=pid, suggested_quantity=Decimal(str(qty))) for pid, qty in quantities.items()
        ]
        db.add(draft)
        db.commit()
        return draft.id
    finally:
        db.close()


def approve_one(client, headers, store_id, quantities) -> dict:
    """초안을 만들어 승인하고 첫 번째 발주를 돌려준다."""
    res = client.post(f"/api/v1/order-drafts/{make_draft(store_id, quantities)}/approve", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["orders"][0]


def get_order(client, headers, order_id) -> dict:
    res = client.get(f"/api/v1/orders/{order_id}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def setup(client):
    headers = owner_with_store(client)
    coffee = create_supplier(client, headers, "커피상사")
    milk_co = create_supplier(client, headers, "서울우유")
    bean = create_product(client, headers, "원두", coffee)
    return headers, store_id_of(client, headers), coffee, milk_co, bean


# ---------- 승인 시 저장 ----------

def test_approve_saves_supplier_on_order(client):
    headers, store_id, coffee, _, bean = setup(client)
    order = approve_one(client, headers, store_id, {bean: 1000})

    db = TestingSession()
    try:
        saved = db.get(Order, order["id"])
        assert (saved.supplier_id, saved.supplier_name) == (coffee, "커피상사")
    finally:
        db.close()


def test_each_split_order_saves_its_own_supplier(client):
    headers, store_id, coffee, milk_co, bean = setup(client)
    milk = create_product(client, headers, "우유", milk_co, unit="ml")
    draft_id = make_draft(store_id, {bean: 1000, milk: 2000})

    orders = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers).json()["orders"]

    db = TestingSession()
    try:
        saved = [(db.get(Order, o["id"]).supplier_id, db.get(Order, o["id"]).supplier_name) for o in orders]
        assert saved == [(coffee, "커피상사"), (milk_co, "서울우유")]
    finally:
        db.close()


# ---------- 조회는 저장값 ----------

def test_changing_product_supplier_keeps_past_order_supplier(client):
    headers, store_id, coffee, milk_co, bean = setup(client)
    order = approve_one(client, headers, store_id, {bean: 1000})

    client.put(f"/api/v1/products/{bean}", json={"supplier_id": milk_co}, headers=headers)

    detail = get_order(client, headers, order["id"])
    assert (detail["supplier_id"], detail["supplier_name"]) == (coffee, "커피상사")
    # 품목 행도 발주 시점 거래처로 보여준다
    assert (detail["items"][0]["supplier_id"], detail["items"][0]["supplier_name"]) == (coffee, "커피상사")

    listed = client.get("/api/v1/orders/", headers=headers).json()
    assert listed[0]["supplier_name"] == "커피상사"


def test_renaming_supplier_keeps_name_at_order_time(client):
    headers, store_id, coffee, _, bean = setup(client)
    order = approve_one(client, headers, store_id, {bean: 1000})

    client.put(f"/api/v1/suppliers/{coffee}", json={"name": "커피상사(신)"}, headers=headers)

    detail = get_order(client, headers, order["id"])
    assert (detail["supplier_id"], detail["supplier_name"]) == (coffee, "커피상사")


def test_deleting_supplier_keeps_name_and_nulls_id(client):
    headers, store_id, coffee, _, bean = setup(client)
    order = approve_one(client, headers, store_id, {bean: 1000})

    assert client.delete(f"/api/v1/suppliers/{coffee}", headers=headers).status_code == 200

    detail = get_order(client, headers, order["id"])
    assert (detail["supplier_id"], detail["supplier_name"]) == (None, "커피상사")
    assert detail["items"][0]["supplier_name"] == "커피상사"


def test_new_order_after_supplier_change_uses_new_supplier(client):
    headers, store_id, coffee, milk_co, bean = setup(client)
    first = approve_one(client, headers, store_id, {bean: 1000})
    client.put(f"/api/v1/products/{bean}", json={"supplier_id": milk_co}, headers=headers)
    second = approve_one(client, headers, store_id, {bean: 500})

    assert get_order(client, headers, first["id"])["supplier_name"] == "커피상사"
    assert get_order(client, headers, second["id"])["supplier_name"] == "서울우유"


# ---------- 저장값이 없는 예전 발주 (#65 이전, 거래처가 섞여 있던 발주) ----------

def test_legacy_order_without_snapshot_shows_item_suppliers(client):
    headers, store_id, coffee, milk_co, bean = setup(client)
    milk = create_product(client, headers, "우유", milk_co, unit="ml")

    db = TestingSession()
    try:
        order = Order(store_id=store_id, status="ORDERED")  # 거래처 저장값 없음
        order.items = [
            OrderItem(product_id=bean, quantity=Decimal("1000")),
            OrderItem(product_id=milk, quantity=Decimal("2000")),
        ]
        db.add(order)
        db.commit()
        order_id = order.id
    finally:
        db.close()

    detail = get_order(client, headers, order_id)
    assert (detail["supplier_id"], detail["supplier_name"]) == (None, None)
    assert [i["supplier_name"] for i in detail["items"]] == ["커피상사", "서울우유"]