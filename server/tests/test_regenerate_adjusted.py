"""초안 재생성 시 오래된 사장님 수정값 처리 (#78, PM 결정 A안).

- 새 추천 수량 == 고칠 때의 추천 수량 → 수정값 유지
- 다르면 → 수정값 초기화 (새 추천 수량으로 발주), previous_adjusted_quantity·suggestion_changed 로 알림,
  이력에 REGENERATE_RESET 기록
"""
from decimal import Decimal

from app.models.forecast import ModelVersion
from app.models.order_draft import OrderDraftItem
from tests.conftest import TestingSession
from tests.test_draft_generate import add_forecasts, generate, setup_bean, store_id_of
from tests.utils import default_supplier_id, owner_with_store


def active_model(name: str) -> int:
    """활성 모델 버전. 모델 종류(name)마다 활성 버전은 1개라 이름을 다르게 만든다.
    같은 메뉴·날짜면 id 가 큰(나중에 만든) 버전의 예측을 쓴다."""
    db = TestingSession()
    try:
        mv = ModelVersion(name=name, version="v1", algorithm="prophet", is_active=True)
        db.add(mv)
        db.commit()
        return mv.id
    finally:
        db.close()


def patch_item(client, headers, draft_id, item_id, qty):
    res = client.patch(
        f"/api/v1/order-drafts/{draft_id}/items/{item_id}", json={"adjusted_quantity": qty}, headers=headers
    )
    assert res.status_code == 200, res.text
    return res.json()


def history(client, headers, draft_id):
    return client.get(f"/api/v1/order-drafts/{draft_id}/history", headers=headers).json()


def setup_adjusted(client):
    """원두 추천 1000 → 사장님이 2000 으로 수정한 상태.

    재고 500, 안전재고 200, 기간 3일, 아메리카노 = 원두 18g
    예측 (10+20+30)잔 → 수요 1080 → 부족분 780 → 1kg 봉지로 올림 = 1000
    """
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=500, supplier_id=default_supplier_id(client, headers))
    add_forecasts(store_id, americano, active_model("demand_a"), {0: 10, 1: 20, 2: 30})

    draft = generate(client, headers)["draft"]
    item_id = draft["items"][0]["id"]
    patch_item(client, headers, draft["id"], item_id, 2000)
    return headers, store_id, americano, draft["id"], item_id


def raise_forecast(store_id, americano):
    """예측을 (100+100+100)잔으로 올린다 → 수요 5400 → 부족분 5100 → 추천 6000."""
    add_forecasts(store_id, americano, active_model("demand_b"), {0: 100, 1: 100, 2: 100})


# ---------- 수정할 때 기준 저장 ----------

def test_adjust_saves_suggestion_at_that_time(client):
    headers, store_id, americano, draft_id, item_id = setup_adjusted(client)

    item = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["items"][0]
    assert item["adjusted_quantity"] == 2000
    assert item["adjusted_base_quantity"] == 1000
    assert item["previous_adjusted_quantity"] is None
    assert item["suggestion_changed"] is False

    logs = history(client, headers, draft_id)
    assert [log["change_type"] for log in logs] == ["OWNER_EDIT"]


# ---------- 추천이 바뀌면 초기화 ----------

def test_regenerate_resets_adjusted_when_suggestion_changes(client):
    headers, store_id, americano, draft_id, item_id = setup_adjusted(client)
    raise_forecast(store_id, americano)

    body = generate(client, headers)
    assert body["created"] is False
    assert body["reset_item_ids"] == [item_id]
    assert "초기화" in body["message"]

    item = body["draft"]["items"][0]
    assert item["id"] == item_id
    assert item["suggested_quantity"] == 6000
    assert item["adjusted_quantity"] is None
    assert item["adjusted_base_quantity"] is None
    assert item["previous_adjusted_quantity"] == 2000
    assert item["suggestion_changed"] is True
    assert item["quantity"] == 6000  # 최종 수량 = 새 추천값

    logs = history(client, headers, draft_id)
    assert [log["change_type"] for log in logs] == ["OWNER_EDIT", "REGENERATE_RESET"]
    reset = logs[1]
    assert (reset["suggested_quantity"], reset["before_quantity"], reset["after_quantity"]) == (6000, 2000, 6000)
    assert reset["changed_by"] is None and reset["item_id"] == item_id


def test_approve_after_reset_orders_new_suggestion(client):
    """이슈 #78 재현: 추천 1000 → 수정 2000 → 재생성 추천 6000 이면 2000 이 아니라 6000 으로 발주."""
    headers, store_id, americano, draft_id, item_id = setup_adjusted(client)
    raise_forecast(store_id, americano)
    generate(client, headers)

    res = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)
    assert res.status_code == 200, res.text
    assert [i["quantity"] for i in res.json()["orders"][0]["items"]] == [6000]


def test_adjust_after_reset_clears_notice(client):
    headers, store_id, americano, draft_id, item_id = setup_adjusted(client)
    raise_forecast(store_id, americano)
    generate(client, headers)

    patch_item(client, headers, draft_id, item_id, 7000)
    item = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()["items"][0]
    assert item["adjusted_quantity"] == 7000
    assert item["adjusted_base_quantity"] == 6000
    assert item["previous_adjusted_quantity"] is None
    assert item["suggestion_changed"] is False

    logs = history(client, headers, draft_id)
    assert [log["change_type"] for log in logs] == ["OWNER_EDIT", "REGENERATE_RESET", "OWNER_EDIT"]
    assert (logs[2]["before_quantity"], logs[2]["after_quantity"]) == (6000, 7000)


def test_regenerate_again_with_same_suggestion_does_not_reset_twice(client):
    headers, store_id, americano, draft_id, item_id = setup_adjusted(client)
    raise_forecast(store_id, americano)
    generate(client, headers)

    body = generate(client, headers)  # 추천 그대로 6000
    assert body["reset_item_ids"] == []
    item = body["draft"]["items"][0]
    assert item["previous_adjusted_quantity"] == 2000  # 사장님이 다시 고치기 전까지 알림 유지
    assert len(history(client, headers, draft_id)) == 2


def test_new_adjustment_is_kept_when_suggestion_same(client):
    """초기화 후 사장님이 다시 고친 값은, 추천이 그대로면 다음 재생성에서도 유지된다."""
    headers, store_id, americano, draft_id, item_id = setup_adjusted(client)
    raise_forecast(store_id, americano)
    generate(client, headers)
    patch_item(client, headers, draft_id, item_id, 7000)

    body = generate(client, headers)
    assert body["reset_item_ids"] == []
    assert body["draft"]["items"][0]["adjusted_quantity"] == 7000


def test_unadjusted_item_is_just_updated(client):
    """사장님이 안 고친 품목은 추천만 바뀌고 초기화 기록도 없다."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=500)
    add_forecasts(store_id, americano, active_model("demand_a"), {0: 10, 1: 20, 2: 30})
    draft_id = generate(client, headers)["draft"]["id"]

    raise_forecast(store_id, americano)
    body = generate(client, headers)
    item = body["draft"]["items"][0]
    assert item["suggested_quantity"] == 6000
    assert item["suggestion_changed"] is False and item["previous_adjusted_quantity"] is None
    assert body["reset_item_ids"] == []
    assert history(client, headers, draft_id) == []


# ---------- 예전 데이터 (adjusted_base_quantity 없음) ----------

def test_legacy_adjustment_without_base_uses_current_suggestion(client):
    """#78 이전에 고친 품목은 기준값이 없다 → 지금 추천 수량을 기준으로 본다."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=500)
    add_forecasts(store_id, americano, active_model("demand_a"), {0: 10, 1: 20, 2: 30})
    draft = generate(client, headers)["draft"]
    item_id = draft["items"][0]["id"]

    db = TestingSession()
    try:
        item = db.get(OrderDraftItem, item_id)
        item.adjusted_quantity = Decimal("2000")  # 기준값 없이 수정값만 있는 예전 데이터
        db.commit()
    finally:
        db.close()

    # 추천 그대로(1000) → 유지
    assert generate(client, headers)["draft"]["items"][0]["adjusted_quantity"] == 2000

    # 추천 변경(6000) → 초기화
    raise_forecast(store_id, americano)
    item = generate(client, headers)["draft"]["items"][0]
    assert item["adjusted_quantity"] is None and item["previous_adjusted_quantity"] == 2000