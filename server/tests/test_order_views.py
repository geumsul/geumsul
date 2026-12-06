"""발주 초안·발주 응답 보강 (#54): 품목명·단위·거래처·단가·금액, 품목 수·합계 금액."""
from tests.utils import default_supplier_id, owner_with_store


def create_supplier(client, headers, name="커피상사") -> int:
    res = client.post("/api/v1/suppliers/", json={"name": name}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def create_product(client, headers, **fields) -> int:
    body = {"name": "원두", "unit": "g", **fields}
    res = client.post("/api/v1/products/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def dummy_draft(client, headers) -> tuple[int, int]:
    """첫 번째 품목으로 추천 10 짜리 초안 → (draft_id, item_id)"""
    body = client.post("/api/v1/order-drafts/dummy", headers=headers).json()
    return body["draft_id"], body["item_id"]


def patch_item(client, headers, draft_id, item_id, qty):
    return client.patch(
        f"/api/v1/order-drafts/{draft_id}/items/{item_id}", json={"adjusted_quantity": qty}, headers=headers
    )


# ---------- 발주 초안 ----------

def test_draft_detail_has_product_supplier_and_amount(client):
    headers = owner_with_store(client)
    supplier_id = create_supplier(client, headers, "커피상사")
    product_id = create_product(client, headers, supplier_id=supplier_id, unit_price=25000, pack_size=1000)
    draft_id, item_id = dummy_draft(client, headers)
    patch_item(client, headers, draft_id, item_id, 2000)  # 2000g = 1kg 봉지 2개

    detail = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()
    assert detail["item_count"] == 1
    assert detail["total_amount"] == 50000

    item = detail["items"][0]
    assert item["product_id"] == product_id
    assert item["product_name"] == "원두" and item["unit"] == "g"
    assert item["supplier_id"] == supplier_id and item["supplier_name"] == "커피상사"
    assert item["unit_price"] == 25000 and item["pack_size"] == 1000
    assert item["suggested_quantity"] == 10 and item["adjusted_quantity"] == 2000
    assert item["quantity"] == 2000
    assert item["amount"] == 50000


def test_draft_list_has_item_count_and_total(client):
    headers = owner_with_store(client)
    create_product(client, headers, unit_price=25000, pack_size=1000)
    draft_id, _ = dummy_draft(client, headers)  # 추천 10g → 250원

    drafts = client.get("/api/v1/order-drafts/", headers=headers).json()
    assert [(d["id"], d["item_count"], d["total_amount"]) for d in drafts] == [(draft_id, 1, 250)]
    assert drafts[0]["items"][0]["product_name"] == "원두"


def test_amount_is_null_without_price(client):
    headers = owner_with_store(client)
    create_product(client, headers)  # 단가 없음
    draft_id, _ = dummy_draft(client, headers)

    detail = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()
    assert detail["items"][0]["amount"] is None
    assert detail["total_amount"] is None
    assert detail["items"][0]["supplier_name"] is None


def test_amount_without_pack_size_uses_unit_price_per_unit(client):
    headers = owner_with_store(client)
    create_product(client, headers, name="컵", unit="ea", unit_price=100)  # 묶음 단위 없음 → 1개 100원
    draft_id, _ = dummy_draft(client, headers)

    detail = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()
    assert detail["items"][0]["amount"] == 1000  # 10개 × 100원


def test_patch_item_response_has_product_fields(client):
    headers = owner_with_store(client)
    create_product(client, headers, unit_price=25000, pack_size=1000)
    draft_id, item_id = dummy_draft(client, headers)

    body = patch_item(client, headers, draft_id, item_id, 500).json()
    assert body["product_name"] == "원두"
    assert body["quantity"] == 500 and body["amount"] == 12500


def test_approve_and_reject_responses_have_totals(client):
    headers = owner_with_store(client)
    create_product(client, headers, unit_price=25000, pack_size=1000, supplier_id=default_supplier_id(client, headers))
    d1, _ = dummy_draft(client, headers)
    approved = client.post(f"/api/v1/order-drafts/{d1}/approve", headers=headers).json()
    assert approved["order_id"] and approved["total_amount"] == 250 and approved["item_count"] == 1

    d2, _ = dummy_draft(client, headers)  # 매장당 대기 초안은 1개라(#79) 승인 후에 만든다
    rejected = client.post(f"/api/v1/order-drafts/{d2}/reject", headers=headers).json()
    assert rejected["status"] == "REJECTED" and rejected["total_amount"] == 250


# ---------- 발주 ----------

def test_order_list_and_detail_have_product_fields(client):
    headers = owner_with_store(client)
    supplier_id = create_supplier(client, headers, "커피상사")
    create_product(client, headers, supplier_id=supplier_id, unit_price=25000, pack_size=1000)
    draft_id, item_id = dummy_draft(client, headers)
    patch_item(client, headers, draft_id, item_id, 3000)
    order_id = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers).json()["order_id"]

    orders = client.get("/api/v1/orders/", headers=headers).json()
    assert [(o["id"], o["item_count"], o["total_amount"]) for o in orders] == [(order_id, 1, 75000)]

    order = client.get(f"/api/v1/orders/{order_id}", headers=headers).json()
    item = order["items"][0]
    assert (item["product_name"], item["unit"], item["supplier_name"]) == ("원두", "g", "커피상사")
    assert item["quantity"] == 3000 and item["amount"] == 75000

    received = client.post(f"/api/v1/orders/{order_id}/receive", headers=headers).json()
    assert received["status"] == "DELIVERED" and received["total_amount"] == 75000