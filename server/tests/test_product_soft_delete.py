"""품목 논리 삭제 (#41): 재고·판매 이력이 있어도 500 없이 삭제되고, 이력은 보존된다."""
from tests.utils import default_supplier_id, owner_with_store

PRODUCTS_URL = "/api/v1/products/"


def create_product(client, headers, name="원두", unit="g", **fields) -> int:
    res = client.post(PRODUCTS_URL, json={"name": name, "unit": unit, **fields}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def receive(client, headers, product_id, amount):
    res = client.post("/api/v1/inventory/receive", json={"product_id": product_id, "amount": amount}, headers=headers)
    assert res.status_code == 200, res.text


def test_delete_product_with_inventory_and_logs(client):
    """FK 가 켜진 상태에서도 재고·재고 이력이 있는 품목을 지울 수 있다 (예전엔 Postgres 에서 500)."""
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 1000)

    res = client.delete(f"{PRODUCTS_URL}{pid}", headers=headers)
    assert res.status_code == 200, res.text

    # 목록·상세·재고 화면에서는 사라짐
    assert client.get(PRODUCTS_URL, headers=headers).json() == []
    assert client.get(f"{PRODUCTS_URL}{pid}", headers=headers).status_code == 404
    assert client.get("/api/v1/inventory/", headers=headers).json() == []

    # 이력은 그대로 남음
    logs = client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()
    assert [(l["change_type"], l["amount"]) for l in logs] == [("RECEIVE", 1000)]


def test_include_inactive_lists_deleted_products(client):
    headers = owner_with_store(client)
    kept = create_product(client, headers, name="우유", unit="ml")
    deleted = create_product(client, headers, name="원두")
    client.delete(f"{PRODUCTS_URL}{deleted}", headers=headers)

    active = client.get(PRODUCTS_URL, headers=headers).json()
    assert [(p["id"], p["is_active"]) for p in active] == [(kept, True)]

    every = client.get(f"{PRODUCTS_URL}?include_inactive=true", headers=headers).json()
    assert sorted((p["id"], p["is_active"]) for p in every) == sorted([(kept, True), (deleted, False)])


def test_deleted_product_cannot_be_updated_or_deleted_again(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    assert client.delete(f"{PRODUCTS_URL}{pid}", headers=headers).status_code == 200

    assert client.put(f"{PRODUCTS_URL}{pid}", json={"name": "x"}, headers=headers).status_code == 404
    assert client.delete(f"{PRODUCTS_URL}{pid}", headers=headers).status_code == 404


def test_delete_product_used_in_orders_and_sales_history(client):
    """발주·판매 이력이 있는 품목도 삭제되고, 발주 이력은 그대로 조회된다."""
    headers = owner_with_store(client)
    bean = create_product(client, headers, supplier_id=default_supplier_id(client, headers))  # 승인하려면 거래처 필요 (#65)
    receive(client, headers, bean, 1000)

    # 발주 이력: 더미 초안 → 승인 → 입고
    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    order_id = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers).json()["order_id"]
    client.post(f"/api/v1/orders/{order_id}/receive", headers=headers)

    # 판매 이력: 메뉴 판매 → 레시피대로 원두 차감
    menu_id = client.post(
        "/api/v1/menus/",
        json={"name": "아메리카노", "price": 4500, "recipe": [{"product_id": bean, "quantity": 18}]},
        headers=headers,
    ).json()["id"]
    csv_text = "sale_date,menu_name,quantity,revenue\n2026-11-01,아메리카노,2,9000\n"
    upload = client.post("/api/v1/sales/upload", files={"file": ("s.csv", csv_text.encode(), "text/csv")}, headers=headers)
    assert upload.json()["saved"] is True

    # 레시피에서 쓰는 중이면 409, 메뉴를 지우면 삭제 가능
    assert client.delete(f"{PRODUCTS_URL}{bean}", headers=headers).status_code == 409
    client.delete(f"/api/v1/menus/{menu_id}", headers=headers)
    assert client.delete(f"{PRODUCTS_URL}{bean}", headers=headers).status_code == 200

    order = client.get(f"/api/v1/orders/{order_id}", headers=headers).json()
    assert [i["product_id"] for i in order["items"]] == [bean]
    assert len(client.get("/api/v1/sales/", headers=headers).json()) == 1


def test_deleted_product_not_allowed_in_recipe(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    client.delete(f"{PRODUCTS_URL}{pid}", headers=headers)

    res = client.post(
        "/api/v1/menus/", json={"name": "라떼", "recipe": [{"product_id": pid, "quantity": 1}]}, headers=headers
    )
    assert res.status_code == 400


def test_dummy_draft_skips_deleted_product(client):
    headers = owner_with_store(client)
    first = create_product(client, headers, name="원두")
    second = create_product(client, headers, name="우유", unit="ml")
    client.delete(f"{PRODUCTS_URL}{first}", headers=headers)

    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    draft = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()
    assert [i["product_id"] for i in draft["items"]] == [second]