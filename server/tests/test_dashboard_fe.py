"""대시보드 summary 프론트 화면 구조 (#54): today_draft, shortages, weekly_order_amount,
weekly_order_change_rate, weekly_sales, weather."""
from datetime import datetime, timedelta, timezone

from app.models.order import Order
from app.services.dashboard_service import today_kst
from tests.conftest import TestingSession
from tests.utils import default_supplier_id, owner_with_store

URL = "/api/v1/dashboard/summary"


def create_product(client, headers, **fields) -> int:
    # 거래처가 있어야 발주(승인)까지 할 수 있다 (#65)
    body = {"name": "원두", "unit": "g", "supplier_id": default_supplier_id(client, headers), **fields}
    res = client.post("/api/v1/products/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def approved_order(client, headers, quantity=None) -> int:
    """더미 초안(첫 품목, 추천 10) → (수량 수정) → 승인 → order_id"""
    body = client.post("/api/v1/order-drafts/dummy", headers=headers).json()
    if quantity is not None:
        client.patch(
            f"/api/v1/order-drafts/{body['draft_id']}/items/{body['item_id']}",
            json={"adjusted_quantity": quantity},
            headers=headers,
        )
    return client.post(f"/api/v1/order-drafts/{body['draft_id']}/approve", headers=headers).json()["order_id"]


def move_order_to(order_id: int, created_at: datetime) -> None:
    """테스트용: 발주 시각을 과거로 옮긴다."""
    db = TestingSession()
    try:
        order = db.get(Order, order_id)
        order.created_at = created_at
        db.commit()
    finally:
        db.close()


def test_empty_store_new_fields(client):
    headers = owner_with_store(client)
    body = client.get(URL, headers=headers).json()

    assert body["today_draft"] is None
    assert body["shortages"] == []
    assert body["weekly_order_amount"] == 0          # 발주 없음
    assert body["weekly_order_change_rate"] is None  # 지난주도 0 → 비교 불가
    assert body["weather"] is None

    sales = body["weekly_sales"]
    assert len(sales) == 7
    assert sales[-1]["date"] == today_kst().isoformat()
    assert sales[0]["date"] == (today_kst() - timedelta(days=6)).isoformat()
    assert all(s["amount"] == 0 for s in sales)


def test_today_draft(client):
    headers = owner_with_store(client)
    create_product(client, headers, unit_price=25000, pack_size=1000)
    client.post("/api/v1/order-drafts/dummy", headers=headers)
    latest = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]

    draft = client.get(URL, headers=headers).json()["today_draft"]
    assert draft == {"id": latest, "item_count": 1, "amount": 250, "status": "PENDING"}  # 10g → 250원


def test_today_draft_amount_null_without_price(client):
    headers = owner_with_store(client)
    create_product(client, headers)
    client.post("/api/v1/order-drafts/dummy", headers=headers)

    assert client.get(URL, headers=headers).json()["today_draft"]["amount"] is None


def test_shortages(client):
    headers = owner_with_store(client)
    milk = create_product(client, headers, name="우유", unit="ml", safety_stock=500)   # 재고 0 → 부족
    cup = create_product(client, headers, name="컵", unit="ea", safety_stock=10)
    client.post("/api/v1/inventory/receive", json={"product_id": cup, "amount": 100}, headers=headers)  # 충분

    shortages = client.get(URL, headers=headers).json()["shortages"]
    assert shortages == [{"item_id": milk, "name": "우유", "stock": 0, "safety_stock": 500, "unit": "ml"}]


def test_weekly_order_amount_and_change_rate(client):
    headers = owner_with_store(client)
    create_product(client, headers, unit_price=25000, pack_size=1000)

    last_week = approved_order(client, headers)            # 10g → 250원
    move_order_to(last_week, datetime.now(timezone.utc) - timedelta(days=7))
    approved_order(client, headers, quantity=20)           # 20g → 500원 (이번 주)

    body = client.get(URL, headers=headers).json()
    assert body["weekly_order_amount"] == 500
    assert body["this_week_order_amount"] == 500
    assert body["weekly_order_change_rate"] == 100.0       # 250 → 500


def test_weekly_order_amount_null_without_price(client):
    headers = owner_with_store(client)
    create_product(client, headers)  # 단가 없음
    approved_order(client, headers)

    body = client.get(URL, headers=headers).json()
    assert body["weekly_order_amount"] is None
    assert body["weekly_order_change_rate"] is None


def test_weekly_sales(client):
    headers = owner_with_store(client)
    client.post("/api/v1/menus/", json={"name": "쿠키", "price": 3000}, headers=headers)
    today = today_kst()
    csv_text = (
        "sale_date,menu_name,quantity,revenue\n"
        f"{today.isoformat()},쿠키,2,6000\n"
        f"{(today - timedelta(days=3)).isoformat()},쿠키,1,3000\n"
        f"{(today - timedelta(days=10)).isoformat()},쿠키,5,15000\n"   # 7일 밖 → 제외
    )
    res = client.post("/api/v1/sales/upload", files={"file": ("s.csv", csv_text.encode(), "text/csv")}, headers=headers)
    assert res.json()["saved"] is True

    sales = client.get(URL, headers=headers).json()["weekly_sales"]
    amounts = {s["date"]: s["amount"] for s in sales}
    assert amounts[today.isoformat()] == 6000
    assert amounts[(today - timedelta(days=3)).isoformat()] == 3000
    assert sum(amounts.values()) == 9000