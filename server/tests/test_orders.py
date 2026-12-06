from tests.utils import auth_headers, default_supplier_id, owner_with_store


def setup_draft(client, headers, names=("양파",)) -> tuple[int, list[int]]:
    supplier_id = default_supplier_id(client, headers)  # 거래처 없는 품목은 승인 불가 (#65)
    for n in names:
        client.post("/api/v1/products/", json={"name": n, "supplier_id": supplier_id}, headers=headers)
    body = client.post("/api/v1/order-drafts/dummy", headers=headers).json()
    detail = client.get(f"/api/v1/order-drafts/{body['draft_id']}", headers=headers).json()
    return body["draft_id"], [i["id"] for i in detail["items"]]


def approve(client, headers, draft_id):
    return client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)


def test_approve_creates_order_automatically(client):
    headers = owner_with_store(client)
    draft_id, _ = setup_draft(client, headers)

    res = approve(client, headers, draft_id)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "APPROVED" and body["order_id"]

    order = client.get(f"/api/v1/orders/{body['order_id']}", headers=headers).json()
    assert order["draft_id"] == draft_id
    assert order["status"] == "ORDERED"
    assert [i["quantity"] for i in order["items"]] == [10]  # AI 추천 수량


def test_order_uses_adjusted_quantity(client):
    headers = owner_with_store(client)
    draft_id, (item_id,) = setup_draft(client, headers)
    client.patch(f"/api/v1/order-drafts/{draft_id}/items/{item_id}", json={"adjusted_quantity": 4}, headers=headers)

    order_id = approve(client, headers, draft_id).json()["order_id"]
    order = client.get(f"/api/v1/orders/{order_id}", headers=headers).json()
    assert [i["quantity"] for i in order["items"]] == [4]


def test_all_zero_quantity_cannot_approve(client):
    headers = owner_with_store(client)
    draft_id, (item_id,) = setup_draft(client, headers)
    client.patch(f"/api/v1/order-drafts/{draft_id}/items/{item_id}", json={"adjusted_quantity": 0}, headers=headers)

    assert approve(client, headers, draft_id).status_code == 400
    # 승인도 취소되어 여전히 PENDING, 발주도 없음
    assert client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["status"] == "PENDING"
    assert client.get("/api/v1/orders/", headers=headers).json() == []


def test_reject_creates_no_order(client):
    headers = owner_with_store(client)
    draft_id, _ = setup_draft(client, headers)
    client.post(f"/api/v1/order-drafts/{draft_id}/reject", headers=headers)

    assert client.get("/api/v1/orders/", headers=headers).json() == []


def test_list_orders_and_status_filter(client):
    headers = owner_with_store(client)
    d1, _ = setup_draft(client, headers)
    o1 = approve(client, headers, d1).json()["order_id"]
    d2 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]  # 대기 초안 1개 (#79)
    o2 = approve(client, headers, d2).json()["order_id"]
    client.post(f"/api/v1/orders/{o1}/receive", headers=headers)

    assert [o["id"] for o in client.get("/api/v1/orders/", headers=headers).json()] == [o2, o1]  # 최신순
    assert [o["id"] for o in client.get("/api/v1/orders/?status=ORDERED", headers=headers).json()] == [o2]
    assert [o["id"] for o in client.get("/api/v1/orders/?status=DELIVERED", headers=headers).json()] == [o1]
    assert client.get("/api/v1/orders/?status=WRONG", headers=headers).status_code == 422


def test_orders_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    draft_id, _ = setup_draft(client, a)
    order_id = approve(client, a, draft_id).json()["order_id"]

    assert client.get("/api/v1/orders/", headers=b).json() == []
    assert client.get(f"/api/v1/orders/{order_id}", headers=b).status_code == 404
    assert client.post(f"/api/v1/orders/{order_id}/receive", headers=b).status_code == 404
    assert client.get(f"/api/v1/orders/{order_id}", headers=a).json()["status"] == "ORDERED"


def test_full_flow_draft_to_inventory(client):
    """초안 → 수량 수정 → 승인(발주 자동 생성) → 입고 → 재고 반영"""
    headers = owner_with_store(client)
    draft_id, (item_id,) = setup_draft(client, headers)
    client.patch(f"/api/v1/order-drafts/{draft_id}/items/{item_id}", json={"adjusted_quantity": 6}, headers=headers)

    order_id = approve(client, headers, draft_id).json()["order_id"]
    res = client.post(f"/api/v1/orders/{order_id}/receive", headers=headers)
    assert res.status_code == 200 and res.json()["status"] == "DELIVERED"

    stock = client.get("/api/v1/inventory/", headers=headers).json()[0]
    assert stock["quantity"] == 6


def test_old_from_draft_endpoint_removed(client):
    headers = owner_with_store(client)
    draft_id, _ = setup_draft(client, headers)
    res = client.post(f"/api/v1/orders/from-draft/{draft_id}", headers=headers)
    assert res.status_code in (404, 405)


def test_orders_require_token(client):
    assert client.get("/api/v1/orders/").status_code == 401
    assert client.get("/api/v1/orders/1").status_code == 401


def test_orders_without_store(client):
    headers = auth_headers(client)
    assert client.get("/api/v1/orders/", headers=headers).status_code == 404