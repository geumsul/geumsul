"""발주 시점 리드타임 저장 (#121).

승인해서 발주를 만들 때 품목 리드타임을 order_items.lead_time 에 저장하고,
입고 예정일은 저장값으로 계산한다 → 나중에 품목 리드타임을 바꿔도 과거 발주 예정일은 그대로.
저장값이 없는 예전 발주는 지금처럼 품목의 현재 리드타임을 쓴다.
"""
from datetime import datetime, timedelta

from app.models.order import OrderItem
from app.services.order_view import order_date_kst
from tests.conftest import TestingSession
from tests.test_order_arrival_date import ORDERED_AT, create_product, insert_order, store_id_of
from tests.utils import owner_with_store


def approve_dummy(client, headers) -> dict:
    """더미 초안(첫 번째 품목 10개)을 승인해서 만든 발주."""
    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    res = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["orders"][0]


def get_order(client, headers, order_id) -> dict:
    res = client.get(f"/api/v1/orders/{order_id}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def expected_date(order: dict, days: int) -> str:
    return (order_date_kst(datetime.fromisoformat(order["created_at"])) + timedelta(days=days)).isoformat()


def test_approve_saves_lead_time_on_order_items(client):
    headers = owner_with_store(client)
    create_product(client, headers, "우유", lead_time=2)
    order = approve_dummy(client, headers)

    with TestingSession() as db:
        item = db.query(OrderItem).filter(OrderItem.order_id == order["id"]).one()
        assert item.lead_time == 2


def test_changing_product_lead_time_keeps_past_arrival_date(client):
    headers = owner_with_store(client)
    product_id = create_product(client, headers, "우유", lead_time=2)
    order = approve_dummy(client, headers)
    before = get_order(client, headers, order["id"])
    assert before["expected_arrival_date"] == expected_date(before, 2)

    client.put(f"/api/v1/products/{product_id}", json={"lead_time": 7}, headers=headers)

    after = get_order(client, headers, order["id"])
    assert after["expected_arrival_date"] == expected_date(after, 2)  # 발주 시점 2일 그대로
    assert after["items"][0]["expected_arrival_date"] == expected_date(after, 2)
    listed = client.get("/api/v1/orders/", headers=headers).json()
    assert listed[0]["expected_arrival_date"] == expected_date(after, 2)


def test_new_order_uses_new_lead_time(client):
    headers = owner_with_store(client)
    product_id = create_product(client, headers, "우유", lead_time=2)
    first = approve_dummy(client, headers)
    client.put(f"/api/v1/products/{product_id}", json={"lead_time": 5}, headers=headers)
    second = approve_dummy(client, headers)

    assert get_order(client, headers, first["id"])["expected_arrival_date"] == expected_date(first, 2)
    assert get_order(client, headers, second["id"])["expected_arrival_date"] == expected_date(second, 5)


def test_legacy_order_without_saved_lead_time_uses_current_value(client):
    """#121 이전 발주(order_items.lead_time 없음)는 품목의 현재 리드타임을 쓴다."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    product_id = create_product(client, headers, "우유", lead_time=2)
    order_id = insert_order(store_id, [product_id], ORDERED_AT)  # lead_time 저장 안 된 발주 (2026-12-03 KST)

    assert get_order(client, headers, order_id)["expected_arrival_date"] == "2026-12-05"
    client.put(f"/api/v1/products/{product_id}", json={"lead_time": 4}, headers=headers)
    assert get_order(client, headers, order_id)["expected_arrival_date"] == "2026-12-07"


def test_saved_zero_lead_time_means_same_day(client):
    """발주 시점 리드타임 0 도 저장값으로 쓴다 (없음과 구분)."""
    headers = owner_with_store(client)
    product_id = create_product(client, headers, "얼음", lead_time=0)
    order = approve_dummy(client, headers)
    client.put(f"/api/v1/products/{product_id}", json={"lead_time": 3}, headers=headers)

    assert get_order(client, headers, order["id"])["expected_arrival_date"] == expected_date(order, 0)