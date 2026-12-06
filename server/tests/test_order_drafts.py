from tests.utils import auth_headers, default_supplier_id, owner_with_store


def setup_draft(client, headers) -> tuple[int, int]:
    """품목 1개 등록 후 더미 초안 생성 → (draft_id, item_id)"""
    supplier_id = default_supplier_id(client, headers)  # 거래처 없는 품목은 승인 불가 (#65)
    client.post("/api/v1/products/", json={"name": "양파", "supplier_id": supplier_id}, headers=headers)
    res = client.post("/api/v1/order-drafts/dummy", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["draft_id"], res.json()["item_id"]


def patch_item(client, headers, draft_id, item_id, qty):
    return client.patch(
        f"/api/v1/order-drafts/{draft_id}/items/{item_id}",
        json={"adjusted_quantity": qty},
        headers=headers,
    )


# ---------- 조회 ----------

def test_list_and_detail_include_reason(client):
    headers = owner_with_store(client)
    draft_id, _ = setup_draft(client, headers)

    drafts = client.get("/api/v1/order-drafts/", headers=headers).json()
    assert [d["id"] for d in drafts] == [draft_id]

    detail = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()
    assert detail["status"] == "PENDING"
    item = detail["items"][0]
    assert item["suggested_quantity"] == 10
    assert item["adjusted_quantity"] is None
    assert item["explanation"]["factors"]           # predict_reason → explanation (#65)
    assert item["explanation"]["cold_start"] is False


def test_list_status_filter(client):
    headers = owner_with_store(client)
    d1, _ = setup_draft(client, headers)
    client.post(f"/api/v1/order-drafts/{d1}/approve", headers=headers)
    d2 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    d3 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]  # d2 는 만료 (#79)

    pending = client.get("/api/v1/order-drafts/?status=PENDING", headers=headers).json()
    assert [d["id"] for d in pending] == [d3]
    expired = client.get("/api/v1/order-drafts/?status=EXPIRED", headers=headers).json()
    assert [d["id"] for d in expired] == [d2]
    assert client.get("/api/v1/order-drafts/?status=WRONG", headers=headers).status_code == 422


def test_drafts_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    draft_id, _ = setup_draft(client, a)

    assert client.get("/api/v1/order-drafts/", headers=b).json() == []
    assert client.get(f"/api/v1/order-drafts/{draft_id}", headers=b).status_code == 404


# ---------- 수량 수정 ----------

def test_adjust_item_quantity(client):
    headers = owner_with_store(client)
    draft_id, item_id = setup_draft(client, headers)

    res = patch_item(client, headers, draft_id, item_id, 7)
    assert res.status_code == 200 and res.json()["adjusted_quantity"] == 7
    assert res.json()["suggested_quantity"] == 10  # AI 추천 값은 그대로 보존

    assert patch_item(client, headers, draft_id, item_id, 0).status_code == 200   # 0 = 발주 안 함
    assert patch_item(client, headers, draft_id, item_id, -1).status_code == 422


def test_adjust_item_wrong_draft(client):
    """다른 초안 id 로 item 을 수정할 수 없다."""
    headers = owner_with_store(client)
    d1, item1 = setup_draft(client, headers)
    d2 = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]

    assert patch_item(client, headers, d2, item1, 5).status_code == 404


def test_cannot_adjust_other_store_item(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    draft_id, item_id = setup_draft(client, a)

    assert patch_item(client, b, draft_id, item_id, 99).status_code == 404
    item = client.get(f"/api/v1/order-drafts/{draft_id}", headers=a).json()["items"][0]
    assert item["adjusted_quantity"] is None


def test_cannot_adjust_after_approve(client):
    headers = owner_with_store(client)
    draft_id, item_id = setup_draft(client, headers)
    client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)

    assert patch_item(client, headers, draft_id, item_id, 5).status_code == 400


def test_old_patch_path_removed(client):
    headers = owner_with_store(client)
    _, item_id = setup_draft(client, headers)
    res = client.patch(f"/api/v1/order-drafts/items/{item_id}", json={"adjusted_quantity": 1}, headers=headers)
    assert res.status_code in (404, 405)


# ---------- 승인 / 반려 ----------

def test_approve(client):
    headers = owner_with_store(client)
    draft_id, _ = setup_draft(client, headers)

    res = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)
    assert res.status_code == 200 and res.json()["status"] == "APPROVED"
    # 두 번 승인 409 (#65) / 승인 후 반려 불가
    assert client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers).status_code == 409
    assert client.post(f"/api/v1/order-drafts/{draft_id}/reject", headers=headers).status_code == 400


def test_reject(client):
    headers = owner_with_store(client)
    draft_id, _ = setup_draft(client, headers)

    res = client.post(f"/api/v1/order-drafts/{draft_id}/reject", headers=headers)
    assert res.status_code == 200 and res.json()["status"] == "REJECTED"
    assert client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers).status_code == 400


def test_cannot_approve_other_store_draft(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    draft_id, _ = setup_draft(client, a)

    assert client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=b).status_code == 404
    assert client.post(f"/api/v1/order-drafts/{draft_id}/reject", headers=b).status_code == 404
    assert client.get(f"/api/v1/order-drafts/{draft_id}", headers=a).json()["status"] == "PENDING"


# ---------- 더미 / 인증 ----------

def test_dummy_without_product(client):
    headers = owner_with_store(client)
    assert client.post("/api/v1/order-drafts/dummy", headers=headers).status_code == 400


def test_order_drafts_require_token(client):
    assert client.get("/api/v1/order-drafts/").status_code == 401
    assert client.post("/api/v1/order-drafts/dummy").status_code == 401


def test_order_drafts_without_store(client):
    headers = auth_headers(client)
    assert client.get("/api/v1/order-drafts/", headers=headers).status_code == 404


# ---------- 2-6: 수정 이력 (피드백 학습용) ----------

def history(client, headers, draft_id):
    return client.get(f"/api/v1/order-drafts/{draft_id}/history", headers=headers)


def test_adjust_creates_history(client):
    headers = owner_with_store(client)
    me = client.get("/api/v1/users/me", headers=headers).json()
    draft_id, item_id = setup_draft(client, headers)

    patch_item(client, headers, draft_id, item_id, 7)    # 10(AI) → 7
    patch_item(client, headers, draft_id, item_id, 12)   # 7 → 12

    logs = history(client, headers, draft_id).json()
    assert [(l["suggested_quantity"], l["before_quantity"], l["after_quantity"]) for l in logs] == [
        (10, 10, 7),
        (10, 7, 12),
    ]
    assert all(l["changed_by"] == me["id"] for l in logs)
    assert all(l["item_id"] == item_id for l in logs)


def test_same_value_is_not_logged_twice(client):
    headers = owner_with_store(client)
    draft_id, item_id = setup_draft(client, headers)

    patch_item(client, headers, draft_id, item_id, 7)
    patch_item(client, headers, draft_id, item_id, 7)   # 같은 값 다시 저장

    assert len(history(client, headers, draft_id).json()) == 1


def test_confirming_ai_value_is_logged(client):
    """AI 추천 수량 그대로 '확정'한 것도 피드백이므로 첫 번째는 기록한다."""
    headers = owner_with_store(client)
    draft_id, item_id = setup_draft(client, headers)

    patch_item(client, headers, draft_id, item_id, 10)  # 추천 10 → 10 (그대로 확정)
    logs = history(client, headers, draft_id).json()
    assert len(logs) == 1 and logs[0]["before_quantity"] == 10 and logs[0]["after_quantity"] == 10


def test_failed_adjust_is_not_logged(client):
    headers = owner_with_store(client)
    draft_id, item_id = setup_draft(client, headers)
    client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)

    assert patch_item(client, headers, draft_id, item_id, 5).status_code == 400
    assert history(client, headers, draft_id).json() == []


def test_history_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    draft_id, item_id = setup_draft(client, a)
    patch_item(client, a, draft_id, item_id, 3)

    assert history(client, b, draft_id).status_code == 404
    assert len(history(client, a, draft_id).json()) == 1