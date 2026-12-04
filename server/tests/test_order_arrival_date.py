"""발주 입고 예정일 expected_arrival_date (#114)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.models.order import Order, OrderItem
from app.models.product import Product
from app.services.order_view import order_date_kst
from tests.conftest import TestingSession
from tests.utils import default_supplier_id, owner_with_store


def store_id_of(client, headers) -> int:
    return client.get("/api/v1/stores/me", headers=headers).json()["id"]


def create_product(client, headers, name, lead_time=1) -> int:
    supplier_id = default_supplier_id(client, headers)
    res = client.post(
        "/api/v1/products/", json={"name": name, "supplier_id": supplier_id, "lead_time": lead_time}, headers=headers
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def clear_lead_time(product_id: int) -> None:
    """리드타임 없음(null) — API 로는 null 로 못 바꾸므로 DB 에서 직접."""
    with TestingSession() as db:
        db.get(Product, product_id).lead_time = None
        db.commit()


def insert_order(store_id: int, product_ids: list[int], created_at: datetime) -> int:
    """발주 시각을 정해서 발주를 직접 만든다 (KST 자정 경계 확인용)."""
    with TestingSession() as db:
        order = Order(
            store_id=store_id,
            status="ORDERED",
            created_at=created_at,
            items=[OrderItem(product_id=pid, quantity=Decimal("1")) for pid in product_ids],
        )
        db.add(order)
        db.commit()
        return order.id


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


# 2026-12-03 10:00 KST
ORDERED_AT = utc(2026, 12, 3, 1, 0)


def test_items_use_own_lead_time_and_order_uses_latest(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    ids = [create_product(client, headers, n, lt) for n, lt in (("우유", 1), ("원두", 3), ("컵", 0))]
    order_id = insert_order(store_id, ids, ORDERED_AT)

    order = client.get(f"/api/v1/orders/{order_id}", headers=headers).json()
    by_product = {i["product_id"]: i["expected_arrival_date"] for i in order["items"]}
    assert by_product == {ids[0]: "2026-12-04", ids[1]: "2026-12-06", ids[2]: "2026-12-03"}  # 리드타임 0 = 당일
    assert order["expected_arrival_date"] == "2026-12-06"  # 가장 늦은 품목 기준

    [listed] = client.get("/api/v1/orders/", headers=headers).json()
    assert listed["expected_arrival_date"] == "2026-12-06"
    assert [i["expected_arrival_date"] for i in listed["items"]] == ["2026-12-04", "2026-12-06", "2026-12-03"]


def test_missing_lead_time_is_null(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    with_lt = create_product(client, headers, "우유", 2)
    without_lt = create_product(client, headers, "원두")
    clear_lead_time(without_lt)

    # 품목 일부만 리드타임 없음 → 그 품목만 null, 발주는 아는 품목 기준
    mixed = client.get(f"/api/v1/orders/{insert_order(store_id, [with_lt, without_lt], ORDERED_AT)}", headers=headers).json()
    assert {i["product_id"]: i["expected_arrival_date"] for i in mixed["items"]} == {
        with_lt: "2026-12-05", without_lt: None,
    }
    assert mixed["expected_arrival_date"] == "2026-12-05"

    # 모든 품목 리드타임 없음 → 발주도 null
    none = client.get(f"/api/v1/orders/{insert_order(store_id, [without_lt], ORDERED_AT)}", headers=headers).json()
    assert none["expected_arrival_date"] is None
    assert none["items"][0]["expected_arrival_date"] is None


def test_order_date_follows_kst_midnight(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    product_id = create_product(client, headers, "우유", 2)

    # UTC 14:59:59 = KST 12-03 23:59:59 → 발주일 12-03
    before = insert_order(store_id, [product_id], utc(2026, 12, 3, 14, 59, 59))
    # UTC 15:00:00 = KST 12-04 00:00:00 → 발주일 12-04 (UTC 날짜는 아직 12-03)
    after = insert_order(store_id, [product_id], utc(2026, 12, 3, 15, 0, 0))

    assert client.get(f"/api/v1/orders/{before}", headers=headers).json()["expected_arrival_date"] == "2026-12-05"
    assert client.get(f"/api/v1/orders/{after}", headers=headers).json()["expected_arrival_date"] == "2026-12-06"


def test_approved_and_received_orders_include_arrival_date(client):
    """실제 흐름(초안 승인 → 발주 → 입고)에서도 응답에 들어간다."""
    headers = owner_with_store(client)
    create_product(client, headers, "양파", 2)
    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    order_id = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers).json()["order_id"]

    order = client.get(f"/api/v1/orders/{order_id}", headers=headers).json()
    # 기대값 = 응답의 발주 시각(created_at)을 KST 날짜로 바꾼 뒤 + 리드타임 2일
    expected = (order_date_kst(datetime.fromisoformat(order["created_at"])) + timedelta(days=2)).isoformat()
    assert order["expected_arrival_date"] == expected
    assert order["items"][0]["expected_arrival_date"] == expected

    received = client.post(f"/api/v1/orders/{order_id}/receive", headers=headers).json()
    assert received["expected_arrival_date"] == order["expected_arrival_date"]
