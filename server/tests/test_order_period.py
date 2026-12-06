"""발주 목록 기간 필터·월 집계 (#120). 날짜는 모두 한국 시간(KST) 기준."""
from datetime import datetime, timezone
from decimal import Decimal

from app.models.order import Order, OrderItem
from app.services.dashboard_service import today_kst
from tests.conftest import TestingSession
from tests.utils import default_supplier_id, owner_with_store


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def store_id_of(client, headers) -> int:
    return client.get("/api/v1/stores/me", headers=headers).json()["id"]


def create_product(client, headers, name, unit_price=None) -> int:
    body = {"name": name, "supplier_id": default_supplier_id(client, headers)}
    if unit_price is not None:
        body["unit_price"] = unit_price
    res = client.post("/api/v1/products/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def insert_order(store_id: int, product_id: int, created_at: datetime, qty="1", status="ORDERED") -> int:
    with TestingSession() as db:
        order = Order(
            store_id=store_id,
            status=status,
            created_at=created_at,
            items=[OrderItem(product_id=product_id, quantity=Decimal(qty))],
        )
        db.add(order)
        db.commit()
        return order.id


def list_ids(client, headers, **params) -> list[int]:
    res = client.get("/api/v1/orders/", params=params, headers=headers)
    assert res.status_code == 200, res.text
    return [o["id"] for o in res.json()]


# ---------- 기간 필터 ----------

def test_period_filter_kst_midnight(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    pid = create_product(client, headers, "우유")

    # UTC 14:59:59 = KST 12-03 23:59:59 / UTC 15:00:00 = KST 12-04 00:00:00
    d3 = insert_order(store_id, pid, utc(2026, 12, 3, 14, 59, 59))
    d4 = insert_order(store_id, pid, utc(2026, 12, 3, 15, 0, 0))
    d5 = insert_order(store_id, pid, utc(2026, 12, 5, 1, 0))

    assert list_ids(client, headers, **{"from": "2026-12-03", "to": "2026-12-03"}) == [d3]
    assert list_ids(client, headers, **{"from": "2026-12-04", "to": "2026-12-04"}) == [d4]
    assert list_ids(client, headers, **{"from": "2026-12-04"}) == [d5, d4]       # to 없음 = 끝까지
    assert list_ids(client, headers, **{"to": "2026-12-04"}) == [d4, d3]          # from 없음 = 처음부터
    assert list_ids(client, headers, **{"from": "2026-12-03", "to": "2026-12-05"}) == [d5, d4, d3]
    assert list_ids(client, headers) == [d5, d4, d3]                               # 필터 없음 = 기존 동작


def test_period_filter_with_status_and_empty(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    pid = create_product(client, headers, "우유")
    ordered = insert_order(store_id, pid, utc(2026, 12, 3, 1, 0))
    insert_order(store_id, pid, utc(2026, 12, 3, 2, 0), status="DELIVERED")

    params = {"from": "2026-12-03", "to": "2026-12-03", "status": "ORDERED"}
    assert list_ids(client, headers, **params) == [ordered]
    assert list_ids(client, headers, **{"from": "2026-11-01", "to": "2026-11-30"}) == []


def test_period_filter_invalid(client):
    headers = owner_with_store(client)
    res = client.get("/api/v1/orders/", params={"from": "2026-12-05", "to": "2026-12-04"}, headers=headers)
    assert res.status_code == 400
    assert "from" in res.json()["detail"]
    assert client.get("/api/v1/orders/", params={"from": "2026-13-01"}, headers=headers).status_code == 422


def test_period_filter_only_my_store(client):
    headers = owner_with_store(client)
    other = owner_with_store(client, email="other@example.com")
    insert_order(store_id_of(client, other), create_product(client, other, "우유"), utc(2026, 12, 3, 1, 0))
    assert list_ids(client, headers, **{"from": "2026-12-01", "to": "2026-12-31"}) == []


# ---------- 월 집계 ----------

def summary(client, headers, month=None) -> dict:
    res = client.get("/api/v1/orders/summary", params={"month": month} if month else {}, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def test_summary_month_boundary_and_amount(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    priced = create_product(client, headers, "우유", unit_price=1000)
    no_price = create_product(client, headers, "원두")

    # UTC 11-30 14:59:59 = KST 11-30 23:59:59 → 11월
    insert_order(store_id, priced, utc(2026, 11, 30, 14, 59, 59), qty="5")
    # UTC 11-30 15:00:00 = KST 12-01 00:00:00 → 12월 (UTC 로는 아직 11월)
    insert_order(store_id, priced, utc(2026, 11, 30, 15, 0, 0), qty="2")
    insert_order(store_id, priced, utc(2026, 12, 10, 1, 0), qty="3", status="DELIVERED")
    insert_order(store_id, no_price, utc(2026, 12, 11, 1, 0))   # 단가 없음 → 금액 합에서 빠짐
    # UTC 12-31 15:00:00 = KST 2027-01-01 → 다음 달
    insert_order(store_id, priced, utc(2026, 12, 31, 15, 0, 0), qty="7")

    dec = summary(client, headers, "2026-12")
    assert dec == {
        "month": "2026-12",
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
        "order_count": 3,
        "total_amount": 5000,      # 2×1000 + 3×1000 (단가 없는 발주 제외)
        "pending_count": 2,        # DELIVERED 1건 제외
    }
    nov = summary(client, headers, "2026-11")
    assert (nov["order_count"], nov["total_amount"], nov["end_date"]) == (1, 5000, "2026-11-30")
    assert summary(client, headers, "2027-01")["order_count"] == 1


def test_summary_empty_and_null_amount(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)

    # 발주 없음 → 0
    empty = summary(client, headers, "2026-02")
    assert empty == {
        "month": "2026-02", "start_date": "2026-02-01", "end_date": "2026-02-28",
        "order_count": 0, "total_amount": 0, "pending_count": 0,
    }

    # 발주는 있는데 단가 있는 품목이 하나도 없음 → null
    insert_order(store_id, create_product(client, headers, "원두"), utc(2026, 2, 10, 1, 0))
    assert summary(client, headers, "2026-02")["total_amount"] is None


def test_summary_default_is_this_month(client):
    headers = owner_with_store(client)
    body = summary(client, headers)
    assert body["month"] == today_kst().strftime("%Y-%m")
    assert body["start_date"] == today_kst().replace(day=1).isoformat()


def test_summary_invalid_month(client):
    headers = owner_with_store(client)
    for bad in ("2026-13", "2026-1", "0000-01", "202612"):
        assert client.get("/api/v1/orders/summary", params={"month": bad}, headers=headers).status_code == 422


def test_summary_requires_token(client):
    assert client.get("/api/v1/orders/summary").status_code == 401
