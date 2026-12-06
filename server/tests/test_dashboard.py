from datetime import timedelta

from app.services.dashboard_service import today_kst
from tests.utils import auth_headers, default_supplier_id, owner_with_store

URL = "/api/v1/dashboard/summary"


def create_product(client, headers, name, safety_stock) -> int:
    # 거래처가 있어야 발주(승인)까지 할 수 있다 (#65)
    body = {"name": name, "safety_stock": safety_stock, "supplier_id": default_supplier_id(client, headers)}
    res = client.post("/api/v1/products/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_empty_store(client):
    headers = owner_with_store(client)
    body = client.get(URL, headers=headers).json()
    assert body["today"] == today_kst().isoformat()
    assert body["pending_drafts_count"] == 0
    assert body["pending_orders_count"] == 0
    assert body["this_week_order_count"] == 0
    assert body["this_week_order_quantity"] == 0
    assert body["this_week_order_amount"] == 0
    assert body["low_stock_count"] == 0 and body["low_stock_items"] == []
    assert body["today_sales_revenue"] == 0
    assert body["unread_alerts_count"] == 0


def test_low_stock_includes_unreceived_and_sorted(client):
    headers = owner_with_store(client)
    onion = create_product(client, headers, "양파", safety_stock=5)    # 0개 → 5 부족
    leek = create_product(client, headers, "대파", safety_stock=10)    # 0개 → 10 부족
    egg = create_product(client, headers, "계란", safety_stock=5)
    client.post("/api/v1/inventory/receive", json={"product_id": egg, "amount": 30}, headers=headers)

    body = client.get(URL, headers=headers).json()
    assert body["low_stock_count"] == 2
    assert [i["product_id"] for i in body["low_stock_items"]] == [leek, onion]  # 많이 부족한 순


def test_drafts_and_orders_counts(client):
    headers = owner_with_store(client)
    create_product(client, headers, "양파", safety_stock=0)
    # 매장당 대기 초안은 1개라(#79) 하나씩 만들고 승인한다
    d1 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    o1 = client.post(f"/api/v1/order-drafts/{d1}/approve", headers=headers).json()["order_id"]
    d2 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    client.post(f"/api/v1/order-drafts/{d2}/approve", headers=headers)
    client.post("/api/v1/order-drafts/dummy", headers=headers)  # 대기 중으로 남김
    client.post(f"/api/v1/orders/{o1}/receive", headers=headers)

    body = client.get(URL, headers=headers).json()
    assert body["pending_drafts_count"] == 1
    assert body["pending_orders_count"] == 1          # d2 발주만 입고 대기
    assert body["this_week_order_count"] == 2
    assert body["this_week_order_quantity"] == 20     # 추천 10개 × 2건


def test_today_sales_revenue(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/menus/", json={"name": "아메리카노", "price": 1000}, headers=headers)
    assert res.status_code == 201, res.text
    today = today_kst()
    yesterday = today - timedelta(days=1)
    csv_text = (
        "sale_date,menu_name,quantity,revenue\n"
        f"{today.isoformat()},아메리카노,3,3000\n"
        f"{yesterday.isoformat()},아메리카노,9,9000\n"
    )
    res = client.post("/api/v1/sales/upload", files={"file": ("s.csv", csv_text.encode(), "text/csv")}, headers=headers)
    assert res.json()["saved"] is True

    assert client.get(URL, headers=headers).json()["today_sales_revenue"] == 3000


def test_unread_alerts_count(client):
    headers = owner_with_store(client)
    a1 = client.post("/api/v1/alerts/dummy", headers=headers).json()["id"]
    client.post("/api/v1/alerts/dummy", headers=headers)
    client.patch(f"/api/v1/alerts/{a1}", headers=headers)

    assert client.get(URL, headers=headers).json()["unread_alerts_count"] == 1


def test_dashboard_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    create_product(client, a, "양파", safety_stock=5)
    client.post("/api/v1/order-drafts/dummy", headers=a)
    client.post("/api/v1/alerts/dummy", headers=a)

    body = client.get(URL, headers=b).json()
    assert body["low_stock_count"] == 0
    assert body["pending_drafts_count"] == 0
    assert body["unread_alerts_count"] == 0


def test_dashboard_requires_token(client):
    assert client.get(URL).status_code == 401


def test_dashboard_without_store(client):
    headers = auth_headers(client)
    assert client.get(URL, headers=headers).status_code == 404