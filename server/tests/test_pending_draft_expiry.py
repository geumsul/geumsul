"""이전 날짜 대기 초안 만료 + 매장당 대기 초안 1개 (#79, PM 결정 A안).

- 새 초안을 만들 때 이전 날짜 PENDING 초안 → EXPIRED
- 매장당 PENDING 은 1개 (DB 부분 유니크 인덱스)
- EXPIRED 초안은 승인·반려·수정 불가(409), 대시보드 대기 건수에서 제외
"""
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.order_draft import OrderDraft, OrderDraftItem
from app.services.dashboard_service import kst_start_utc, today_kst
from app.services.draft_generation_service import DraftGenerationService
from tests.conftest import TestingSession
from tests.test_draft_generate import add_forecasts, generate, model_version, setup_bean, store_id_of
from tests.utils import owner_with_store

EXPIRED_DETAIL = "날짜가 지나 만료된 초안입니다. 새 초안을 만들어 주세요."


def yesterday_draft(store_id, product_id) -> tuple[int, int]:
    """어제(한국 시간) 만들어진 대기 초안 → (draft_id, item_id)"""
    db = TestingSession()
    try:
        draft = OrderDraft(
            store_id=store_id,
            status="PENDING",
            created_at=kst_start_utc(today_kst()) - timedelta(hours=1),
        )
        draft.items = [OrderDraftItem(product_id=product_id, suggested_quantity=Decimal("500"))]
        db.add(draft)
        db.commit()
        return draft.id, draft.items[0].id
    finally:
        db.close()


def draft_status(client, headers, draft_id) -> str:
    return client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["status"]


def setup_store(client, stock=0):
    """원두 + 아메리카노 예측 → 오늘 생성하면 원두가 부족한 상태."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=stock)
    add_forecasts(store_id, americano, model_version(), {0: 10, 1: 20, 2: 30})
    return headers, store_id, bean


# ---------- 생성 시 만료 ----------

def test_generate_expires_previous_day_pending_draft(client):
    headers, store_id, bean = setup_store(client)
    old_id, _ = yesterday_draft(store_id, bean)

    body = generate(client, headers)
    assert body["created"] is True
    assert body["expired_draft_ids"] == [old_id]
    assert "만료" in body["message"]
    assert draft_status(client, headers, old_id) == "EXPIRED"

    pending = client.get("/api/v1/order-drafts/?status=PENDING", headers=headers).json()
    assert [d["id"] for d in pending] == [body["draft"]["id"]]


def test_generate_expires_old_draft_even_when_nothing_to_order(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean = client.post("/api/v1/products/", json={"name": "원두", "unit": "g"}, headers=headers).json()["id"]
    old_id, _ = yesterday_draft(store_id, bean)

    body = generate(client, headers)  # 안전재고 0, 예측 없음 → 부족한 재료 없음
    assert body["draft"] is None and body["created"] is False
    assert body["expired_draft_ids"] == [old_id]
    assert draft_status(client, headers, old_id) == "EXPIRED"


def test_generate_updates_today_draft_without_expiring(client):
    headers, store_id, bean = setup_store(client)
    first = generate(client, headers)

    body = generate(client, headers)
    assert body["created"] is False
    assert body["draft"]["id"] == first["draft"]["id"]
    assert body["expired_draft_ids"] == []
    assert draft_status(client, headers, first["draft"]["id"]) == "PENDING"


def test_approved_and_rejected_drafts_are_not_expired(client):
    headers, store_id, bean = setup_store(client)
    old_id, _ = yesterday_draft(store_id, bean)
    client.post(f"/api/v1/order-drafts/{old_id}/reject", headers=headers)

    body = generate(client, headers)
    assert body["expired_draft_ids"] == []
    assert draft_status(client, headers, old_id) == "REJECTED"


def test_other_store_pending_draft_is_not_expired(client):
    a_headers, a_store, a_bean = setup_store(client)
    b = owner_with_store(client, email="b@geumsul.com")
    b_store = store_id_of(client, b)
    b_bean = client.post("/api/v1/products/", json={"name": "원두", "unit": "g"}, headers=b).json()["id"]
    b_old, _ = yesterday_draft(b_store, b_bean)

    generate(client, a_headers)
    assert draft_status(client, b, b_old) == "PENDING"


# ---------- 만료된 초안 ----------

def test_expired_draft_cannot_be_approved_rejected_or_adjusted(client):
    headers, store_id, bean = setup_store(client)
    old_id, item_id = yesterday_draft(store_id, bean)
    generate(client, headers)

    approve = client.post(f"/api/v1/order-drafts/{old_id}/approve", headers=headers)
    reject = client.post(f"/api/v1/order-drafts/{old_id}/reject", headers=headers)
    patch = client.patch(
        f"/api/v1/order-drafts/{old_id}/items/{item_id}", json={"adjusted_quantity": 1}, headers=headers
    )
    for res in (approve, reject, patch):
        assert res.status_code == 409 and res.json()["detail"] == EXPIRED_DETAIL


def test_expired_status_filter_and_dashboard_count(client):
    headers, store_id, bean = setup_store(client)
    old_id, _ = yesterday_draft(store_id, bean)
    new_id = generate(client, headers)["draft"]["id"]

    expired = client.get("/api/v1/order-drafts/?status=EXPIRED", headers=headers).json()
    assert [d["id"] for d in expired] == [old_id]
    assert client.get("/api/v1/dashboard/summary", headers=headers).json()["pending_drafts_count"] == 1
    assert new_id != old_id


# ---------- 매장당 PENDING 1개 ----------

def test_db_allows_only_one_pending_draft_per_store(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)

    db = TestingSession()
    try:
        db.add(OrderDraft(store_id=store_id, status="PENDING"))
        db.commit()
        db.add(OrderDraft(store_id=store_id, status="APPROVED"))  # 다른 상태는 여러 개 가능
        db.commit()
        db.add(OrderDraft(store_id=store_id, status="PENDING"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_dummy_draft_expires_existing_pending(client):
    headers = owner_with_store(client)
    client.post("/api/v1/products/", json={"name": "원두", "unit": "g"}, headers=headers)
    d1 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    d2 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]

    assert draft_status(client, headers, d1) == "EXPIRED"
    assert draft_status(client, headers, d2) == "PENDING"


def test_generate_retries_after_concurrent_insert(client, monkeypatch):
    """다른 요청이 먼저 PENDING 초안을 만들어 인덱스에 걸리면, 다시 시도해서 그 초안을 갱신한다."""
    headers, store_id, bean = setup_store(client)
    real = DraftGenerationService._generate
    calls = []

    def first_call_conflicts(db, sid, today):
        calls.append(sid)
        if len(calls) == 1:
            # 동시에 들어온 다른 요청이 먼저 오늘 초안을 만든 상황
            other = TestingSession()
            try:
                other.add(OrderDraft(store_id=sid, status="PENDING"))
                other.commit()
            finally:
                other.close()
            raise IntegrityError("INSERT", {}, Exception("uq_order_drafts_store_pending"))
        return real(db, sid, today)

    monkeypatch.setattr(DraftGenerationService, "_generate", staticmethod(first_call_conflicts))
    body = generate(client, headers)

    assert len(calls) == 2
    assert body["created"] is False  # 먼저 만들어진 초안을 갱신
    assert len(client.get("/api/v1/order-drafts/?status=PENDING", headers=headers).json()) == 1