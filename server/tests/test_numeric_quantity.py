"""수량 numeric(12,3) 전환: 소수 수량 저장·계산·응답 형식 테스트."""
from tests.utils import default_supplier_id, owner_with_store

SALES_HEADER = "sale_date,menu_name,quantity,revenue\n"


def create_product(client, headers, name="우유", safety_stock=0) -> int:
    # 거래처가 있어야 발주(승인)까지 할 수 있다 (#65)
    body = {"name": name, "unit": "ml", "safety_stock": safety_stock, "supplier_id": default_supplier_id(client, headers)}
    res = client.post("/api/v1/products/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def stock_of(client, headers, product_id):
    items = client.get("/api/v1/inventory/", headers=headers).json()
    return next(i for i in items if i["product_id"] == product_id)


def test_decimal_receive_and_adjust(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers, safety_stock=1.5)

    res = client.post("/api/v1/inventory/receive", json={"product_id": pid, "amount": 2.5}, headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["current_quantity"] == 2.5

    res = client.post(
        "/api/v1/inventory/adjust",
        json={"product_id": pid, "amount": -0.75, "change_type": "DISCARD"},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    assert res.json()["current_quantity"] == 1.75

    stock = stock_of(client, headers, pid)
    assert stock["quantity"] == 1.75 and stock["safety_stock"] == 1.5
    assert stock["is_low_stock"] is False

    logs = client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()
    assert sorted((l["amount"], l["after_quantity"]) for l in logs) == [(-0.75, 1.75), (2.5, 2.5)]


def test_quantity_is_json_number_not_string(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    client.post("/api/v1/inventory/receive", json={"product_id": pid, "amount": "2.5"}, headers=headers)

    stock = stock_of(client, headers, pid)
    assert isinstance(stock["quantity"], float) and stock["quantity"] == 2.5


def test_more_than_three_decimals_rejected(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)

    res = client.post("/api/v1/inventory/receive", json={"product_id": pid, "amount": 2.5555}, headers=headers)
    assert res.status_code == 422
    assert stock_of(client, headers, pid)["quantity"] == 0


def test_negative_stock_message_has_no_trailing_zeros(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    client.post("/api/v1/inventory/receive", json={"product_id": pid, "amount": 1.5}, headers=headers)

    res = client.post(
        "/api/v1/inventory/adjust",
        json={"product_id": pid, "amount": -2, "change_type": "DISCARD"},
        headers=headers,
    )
    assert res.status_code == 400
    assert "(현재 1.5, 변동 -2)" in res.json()["detail"]


def test_decimal_draft_quantity_flows_to_order_and_inventory(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    body = client.post("/api/v1/order-drafts/dummy", headers=headers).json()
    draft_id, item_id = body["draft_id"], body["item_id"]

    res = client.patch(
        f"/api/v1/order-drafts/{draft_id}/items/{item_id}", json={"adjusted_quantity": 1.5}, headers=headers
    )
    assert res.status_code == 200 and res.json()["adjusted_quantity"] == 1.5

    logs = client.get(f"/api/v1/order-drafts/{draft_id}/history", headers=headers).json()
    assert [(l["before_quantity"], l["after_quantity"]) for l in logs] == [(10, 1.5)]

    order_id = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers).json()["order_id"]
    order = client.get(f"/api/v1/orders/{order_id}", headers=headers).json()
    assert [i["quantity"] for i in order["items"]] == [1.5]

    summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert summary["this_week_order_quantity"] == 1.5  # int() 로 잘리지 않음

    assert client.post(f"/api/v1/orders/{order_id}/receive", headers=headers).status_code == 200
    assert stock_of(client, headers, pid)["quantity"] == 1.5


def upload_sales(client, headers, csv_text: str):
    return client.post(
        "/api/v1/sales/upload", files={"file": ("sales.csv", csv_text.encode(), "text/csv")}, headers=headers
    ).json()


def test_decimal_sales_csv(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)  # 우유 (ml)
    client.post("/api/v1/inventory/receive", json={"product_id": pid, "amount": 5000}, headers=headers)
    res = client.post(
        "/api/v1/menus/",
        json={"name": "라떼", "price": 2000, "recipe": [{"product_id": pid, "quantity": 200}]},
        headers=headers,
    )
    assert res.status_code == 201, res.text

    # 잘못된 줄이 있으면 아무것도 저장하지 않음
    body = upload_sales(
        client,
        headers,
        SALES_HEADER
        + "2026-11-01,라떼,2.5,5000\n"    # 2행 정상 (소수)
        + "2026-11-01,라떼,0.25,500\n"    # 3행 정상
        + "2026-11-02,라떼,1.2345,100\n"  # 4행 소수 넷째 자리 → 실패
        + "2026-11-03,라떼,NaN,100\n",    # 5행 NaN → 실패
    )
    assert body["saved"] is False and body["failed"] == 2
    assert [e["row"] for e in body["failures"]] == [4, 5]
    assert client.get("/api/v1/sales/", headers=headers).json() == []

    # 정상 줄만 다시 올리면 같은 날짜 합산 2.75, 우유 2.75 × 200 = 550 차감
    body = upload_sales(
        client,
        headers,
        SALES_HEADER + "2026-11-01,라떼,2.5,5000\n" + "2026-11-01,라떼,0.25,500\n",
    )
    assert body["saved"] is True and body["created"] == 1

    sales = client.get("/api/v1/sales/", headers=headers).json()
    assert [(s["quantity"], s["revenue"]) for s in sales] == [(2.75, 5500)]
    assert stock_of(client, headers, pid)["quantity"] == 4450


def test_decimal_min_order_quantity(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/suppliers/", json={"name": "서울우유", "min_order_quantity": 1.5}, headers=headers)
    assert res.status_code == 201, res.text
    assert res.json()["min_order_quantity"] == 1.5