"""초안 승인 시 거래처별 발주 분리 + 재승인 409 (#65)."""
from decimal import Decimal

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
    body = {"name": name, "unit": unit, "supplier_id": supplier_id}
    res = client.post("/api/v1/products/", json=body, headers=headers)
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


def approve(client, headers, draft_id):
    return client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)


def setup(client):
    """거래처 2곳(커피상사, 서울우유) + 거래처 없는 품목 1개(컵)."""
    headers = owner_with_store(client)
    coffee = create_supplier(client, headers, "커피상사")
    milk_co = create_supplier(client, headers, "서울우유")
    ids = {
        "bean": create_product(client, headers, "원두", coffee),
        "syrup": create_product(client, headers, "시럽", coffee, unit="ml"),
        "milk": create_product(client, headers, "우유", milk_co, unit="ml"),
        "cup": create_product(client, headers, "컵", None, unit="ea"),
    }
    return headers, store_id_of(client, headers), {"coffee": coffee, "milk": milk_co}, ids


# ---------- 거래처별 분리 ----------

def test_approve_splits_orders_by_supplier(client):
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 1000, p["milk"]: 2000, p["syrup"]: 750})

    res = approve(client, headers, draft_id)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "APPROVED"
    assert len(body["order_ids"]) == 2
    assert body["order_id"] == body["order_ids"][0]

    # 거래처 id 순 (커피상사 → 서울우유)
    orders = body["orders"]
    assert [o["supplier_id"] for o in orders] == [suppliers["coffee"], suppliers["milk"]]
    assert [o["supplier_name"] for o in orders] == ["커피상사", "서울우유"]
    assert [sorted(i["product_id"] for i in o["items"]) for o in orders] == [
        sorted([p["bean"], p["syrup"]]),
        [p["milk"]],
    ]
    assert all(o["draft_id"] == draft_id and o["status"] == "ORDERED" for o in orders)

    listed = client.get("/api/v1/orders/", headers=headers).json()
    assert sorted(o["id"] for o in listed) == sorted(body["order_ids"])


# ---------- 거래처 미지정 품목 (PR #76 리뷰 1번) ----------

def test_unassigned_supplier_blocks_approve(client):
    """거래처가 없는 품목이 있으면 400 + 품목명 목록, 발주는 하나도 안 생기고 초안은 PENDING."""
    headers, store_id, suppliers, p = setup(client)
    ice = create_product(client, headers, "얼음", None)
    draft_id = make_draft(store_id, {p["bean"]: 1000, p["cup"]: 50, ice: 3000})

    res = approve(client, headers, draft_id)
    assert res.status_code == 400
    assert res.json()["detail"] == "거래처가 지정되지 않은 품목이 있어 발주할 수 없습니다: 컵, 얼음"

    assert client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["status"] == "PENDING"
    assert client.get("/api/v1/orders/", headers=headers).json() == []


def test_unassigned_item_with_zero_quantity_is_ok(client):
    """거래처 없는 품목이라도 0개로 고쳐서 발주에서 빠지면 승인된다."""
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 1000, p["cup"]: 50})
    cup_item = next(
        i for i in client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["items"]
        if i["product_id"] == p["cup"]
    )
    client.patch(f"/api/v1/order-drafts/{draft_id}/items/{cup_item['id']}", json={"adjusted_quantity": 0}, headers=headers)

    body = approve(client, headers, draft_id).json()
    assert [o["supplier_id"] for o in body["orders"]] == [suppliers["coffee"]]


def test_approve_after_assigning_supplier(client):
    """400 을 받은 뒤 품목에 거래처를 지정하면 같은 초안을 승인할 수 있다."""
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["cup"]: 50})
    assert approve(client, headers, draft_id).status_code == 400

    client.put(f"/api/v1/products/{p['cup']}", json={"supplier_id": suppliers["milk"]}, headers=headers)
    body = approve(client, headers, draft_id).json()
    assert [o["supplier_name"] for o in body["orders"]] == ["서울우유"]


def test_single_supplier_makes_one_order(client):
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 1000, p["syrup"]: 750})

    body = approve(client, headers, draft_id).json()
    assert len(body["order_ids"]) == 1
    assert body["orders"][0]["supplier_name"] == "커피상사"


def test_zero_quantity_items_are_left_out(client):
    """0개로 고친 품목은 빠지고, 그 거래처 품목이 전부 0이면 그 거래처 발주도 만들지 않는다."""
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 1000, p["milk"]: 2000})
    milk_item = next(
        i for i in client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["items"]
        if i["product_id"] == p["milk"]
    )
    client.patch(
        f"/api/v1/order-drafts/{draft_id}/items/{milk_item['id']}", json={"adjusted_quantity": 0}, headers=headers
    )

    body = approve(client, headers, draft_id).json()
    assert [o["supplier_id"] for o in body["orders"]] == [suppliers["coffee"]]


def test_adjusted_quantity_is_used(client):
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 1000})
    item_id = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["items"][0]["id"]
    client.patch(f"/api/v1/order-drafts/{draft_id}/items/{item_id}", json={"adjusted_quantity": 3000}, headers=headers)

    order = approve(client, headers, draft_id).json()["orders"][0]
    assert [i["quantity"] for i in order["items"]] == [3000]


# ---------- 중복 승인 ----------

def test_approve_twice_returns_409_and_creates_no_more_orders(client):
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 1000, p["milk"]: 2000})

    assert approve(client, headers, draft_id).status_code == 200
    res = approve(client, headers, draft_id)
    assert res.status_code == 409
    assert len(client.get("/api/v1/orders/", headers=headers).json()) == 2


def test_rejected_draft_cannot_be_approved(client):
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 1000})
    client.post(f"/api/v1/order-drafts/{draft_id}/reject", headers=headers)

    assert approve(client, headers, draft_id).status_code == 400
    assert client.get("/api/v1/orders/", headers=headers).json() == []


def test_failed_approve_keeps_draft_pending(client):
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["bean"]: 0, p["milk"]: 0})  # 발주할 품목 없음

    assert approve(client, headers, draft_id).status_code == 400
    assert client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["status"] == "PENDING"
    assert client.get("/api/v1/orders/", headers=headers).json() == []


# ---------- 발주 조회 ----------

def test_order_detail_has_supplier(client):
    headers, store_id, suppliers, p = setup(client)
    draft_id = make_draft(store_id, {p["milk"]: 2000})
    order_id = approve(client, headers, draft_id).json()["order_id"]

    order = client.get(f"/api/v1/orders/{order_id}", headers=headers).json()
    assert (order["supplier_id"], order["supplier_name"]) == (suppliers["milk"], "서울우유")


def test_other_store_cannot_approve(client):
    headers, store_id, suppliers, p = setup(client)
    other = owner_with_store(client, email="other@geumsul.com")
    draft_id = make_draft(store_id, {p["bean"]: 1000})

    assert approve(client, other, draft_id).status_code == 404
    assert client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["status"] == "PENDING"
