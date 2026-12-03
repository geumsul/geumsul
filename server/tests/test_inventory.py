from tests.utils import auth_headers, default_supplier_id, owner_with_store


def create_product(client, headers, name="양파", safety_stock=5) -> int:
    # 거래처가 있어야 발주(승인)까지 할 수 있다 (#65)
    body = {"name": name, "unit": "g", "safety_stock": safety_stock, "supplier_id": default_supplier_id(client, headers)}
    res = client.post("/api/v1/products/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def receive(client, headers, product_id, amount, notes=None):
    body = {"product_id": product_id, "amount": amount}
    if notes is not None:
        body["notes"] = notes
    return client.post("/api/v1/inventory/receive", json=body, headers=headers)


def adjust(client, headers, product_id, amount, change_type="DISCARD"):
    return client.post(
        "/api/v1/inventory/adjust",
        json={"product_id": product_id, "amount": amount, "change_type": change_type},
        headers=headers,
    )


def stocktake(client, headers, product_id, actual_quantity, notes=None):
    body = {"product_id": product_id, "actual_quantity": actual_quantity}
    if notes is not None:
        body["notes"] = notes
    return client.post("/api/v1/inventory/stocktake", json=body, headers=headers)


def stock_of(client, headers, product_id) -> dict:
    items = client.get("/api/v1/inventory/", headers=headers).json()
    return next(i for i in items if i["product_id"] == product_id)


# ---------- 재고 현황 ----------

def test_unreceived_product_is_listed_as_zero(client):
    """한 번도 입고 안 된 품목도 목록에 나오고 부족으로 표시된다."""
    headers = owner_with_store(client)
    pid = create_product(client, headers, safety_stock=5)

    item = stock_of(client, headers, pid)
    assert item["quantity"] == 0
    assert item["is_low_stock"] is True
    assert item["last_updated"] is None
    assert item["product_name"] == "양파" and item["unit"] == "g"


def test_low_only_filter(client):
    headers = owner_with_store(client)
    onion = create_product(client, headers, name="양파", safety_stock=5)
    leek = create_product(client, headers, name="대파", safety_stock=5)
    receive(client, headers, onion, 20)  # 양파는 충분, 대파는 0

    low = client.get("/api/v1/inventory/?low_only=true", headers=headers).json()
    assert [i["product_id"] for i in low] == [leek]


def test_inventory_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    create_product(client, a, name="A양파")
    create_product(client, b, name="B대파")

    names = [i["product_name"] for i in client.get("/api/v1/inventory/", headers=a).json()]
    assert names == ["A양파"]


# ---------- 입고 ----------

def test_receive_increases_quantity_and_logs(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)

    res = receive(client, headers, pid, 10)
    assert res.status_code == 200
    assert res.json()["current_quantity"] == 10
    receive(client, headers, pid, 5)

    item = stock_of(client, headers, pid)
    assert item["quantity"] == 15 and item["is_low_stock"] is False

    logs = client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()
    assert [(l["change_type"], l["amount"], l["after_quantity"]) for l in logs] == [
        ("RECEIVE", 5, 15),   # 최신순
        ("RECEIVE", 10, 10),
    ]


def test_receive_zero_or_negative_rejected(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    assert receive(client, headers, pid, 0).status_code == 422
    assert receive(client, headers, pid, -5).status_code == 422


def test_receive_other_store_product(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    b_pid = create_product(client, b)

    assert receive(client, a, b_pid, 10).status_code == 404
    assert stock_of(client, b, b_pid)["quantity"] == 0


# ---------- 실사 (실제 수량 입력, #31) ----------

def test_stocktake_sets_actual_quantity_and_logs_difference(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 1000)

    res = stocktake(client, headers, pid, 850, notes="주간 실사")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["before_quantity"] == 1000
    assert body["actual_quantity"] == 850
    assert body["difference"] == -150
    assert body["current_quantity"] == 850
    assert stock_of(client, headers, pid)["quantity"] == 850

    log = client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()[0]  # 최신
    assert (log["change_type"], log["amount"], log["after_quantity"]) == ("ADJUST", -150, 850)
    assert log["notes"] == "실사: 장부 1000 → 실제 850 (주간 실사)"


def test_stocktake_more_than_book(client):
    """실제가 장부보다 많으면 + 로 반영된다."""
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 10)

    body = stocktake(client, headers, pid, 12.5).json()
    assert body["difference"] == 2.5 and body["current_quantity"] == 12.5


def test_stocktake_never_received_product(client):
    """한 번도 입고 안 된 품목(장부 0)도 실사로 재고를 잡을 수 있다."""
    headers = owner_with_store(client)
    pid = create_product(client, headers)

    body = stocktake(client, headers, pid, 30).json()
    assert body["before_quantity"] == 0 and body["difference"] == 30
    assert stock_of(client, headers, pid)["quantity"] == 30


def test_stocktake_to_zero(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 7)

    body = stocktake(client, headers, pid, 0).json()
    assert body["difference"] == -7 and body["current_quantity"] == 0


def test_stocktake_same_quantity_still_logged(client):
    """차이가 0 이어도 실사한 기록은 남는다."""
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 10)

    body = stocktake(client, headers, pid, 10).json()
    assert body["difference"] == 0 and body["current_quantity"] == 10

    logs = client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()
    assert [(l["change_type"], l["amount"]) for l in logs] == [("ADJUST", 0), ("RECEIVE", 10)]


def test_stocktake_invalid_input(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 10)

    assert stocktake(client, headers, pid, -1).status_code == 422        # 음수
    assert stocktake(client, headers, pid, 1.2345).status_code == 422    # 소수 넷째 자리
    assert stocktake(client, headers, pid, "abc").status_code == 422     # 숫자 아님
    res = client.post("/api/v1/inventory/stocktake", json={"product_id": pid}, headers=headers)
    assert res.status_code == 422                                        # 수량 없음

    assert stock_of(client, headers, pid)["quantity"] == 10
    assert len(client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()) == 1


def test_stocktake_other_store_product(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    b_pid = create_product(client, b)
    receive(client, b, b_pid, 10)

    assert stocktake(client, a, b_pid, 0).status_code == 404
    assert stock_of(client, b, b_pid)["quantity"] == 10


def test_stocktake_requires_token(client):
    res = client.post("/api/v1/inventory/stocktake", json={"product_id": 1, "actual_quantity": 1})
    assert res.status_code == 401


# ---------- 폐기 ----------

def test_discard_must_be_negative(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 10)

    assert adjust(client, headers, pid, 3).status_code == 422
    res = adjust(client, headers, pid, -3)
    assert res.status_code == 200 and res.json()["current_quantity"] == 7


def test_adjust_invalid_input(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    assert adjust(client, headers, pid, 0).status_code == 422                          # 0 변동
    assert adjust(client, headers, pid, -1, change_type="ADJUST").status_code == 422   # 실사는 /stocktake 로
    assert adjust(client, headers, pid, -1, change_type="RECEIVE").status_code == 422  # 허용 안 된 유형
    assert adjust(client, headers, pid, -1, change_type="LOST").status_code == 422


def test_cannot_go_below_zero(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    receive(client, headers, pid, 3)

    res = adjust(client, headers, pid, -5, change_type="DISCARD")
    assert res.status_code == 400
    assert stock_of(client, headers, pid)["quantity"] == 3

    # 실패한 변동은 이력에 남지 않는다
    logs = client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()
    assert len(logs) == 1


# ---------- 이력 ----------

def test_logs_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    a_pid = create_product(client, a)
    receive(client, a, a_pid, 10)

    assert client.get("/api/v1/inventory/logs", headers=b).json() == []
    assert len(client.get("/api/v1/inventory/logs", headers=a).json()) == 1


def test_logs_limit(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    for _ in range(5):
        receive(client, headers, pid, 1)

    assert len(client.get("/api/v1/inventory/logs?limit=3", headers=headers).json()) == 3
    assert client.get("/api/v1/inventory/logs?limit=0", headers=headers).status_code == 422


# ---------- 발주 입고 → 재고 반영 ----------

def test_order_receive_reflects_inventory(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)

    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    res = client.post(f"/api/v1/order-drafts/{draft_id}/approve", headers=headers)
    assert res.status_code == 200
    order_id = res.json()["order_id"]

    res = client.post(f"/api/v1/orders/{order_id}/receive", headers=headers)
    assert res.status_code == 200 and res.json()["status"] == "DELIVERED"

    assert stock_of(client, headers, pid)["quantity"] == 10  # dummy 초안 추천 수량
    logs = client.get(f"/api/v1/inventory/logs?product_id={pid}", headers=headers).json()
    assert logs[0]["notes"] == f"발주번호 #{order_id} 자동 입고"

    # 두 번 입고 처리 불가
    assert client.post(f"/api/v1/orders/{order_id}/receive", headers=headers).status_code == 400


# ---------- 인증 ----------

def test_inventory_require_token(client):
    assert client.get("/api/v1/inventory/").status_code == 401
    assert client.get("/api/v1/inventory/logs").status_code == 401
    assert client.post("/api/v1/inventory/receive", json={"product_id": 1, "amount": 1}).status_code == 401


def test_inventory_without_store(client):
    headers = auth_headers(client)
    assert client.get("/api/v1/inventory/", headers=headers).status_code == 404