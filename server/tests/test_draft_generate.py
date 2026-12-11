"""예측 기반 발주 초안 생성 (#65): POST /order-drafts/generate."""
from datetime import timedelta
from decimal import Decimal

from app.models.forecast import Forecast, ModelVersion
from app.services.dashboard_service import today_kst
from tests.conftest import TestingSession
from tests.utils import default_supplier_id, owner_with_store

GENERATE_URL = "/api/v1/order-drafts/generate"


# ---------- 헬퍼 ----------

def store_id_of(client, headers) -> int:
    return client.get("/api/v1/stores/me", headers=headers).json()["id"]


def create_product(client, headers, name="원두", unit="g", **fields) -> int:
    res = client.post("/api/v1/products/", json={"name": name, "unit": unit, **fields}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def receive(client, headers, product_id, amount):
    res = client.post("/api/v1/inventory/receive", json={"product_id": product_id, "amount": amount}, headers=headers)
    assert res.status_code == 200, res.text


def create_menu(client, headers, name, recipe) -> int:
    res = client.post("/api/v1/menus/", json={"name": name, "price": 4500, "recipe": recipe}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def model_version(version="v1", active=True) -> int:
    db = TestingSession()
    try:
        mv = ModelVersion(name="menu_demand", version=version, algorithm="prophet", is_active=active)
        db.add(mv)
        db.commit()
        return mv.id
    finally:
        db.close()


def add_forecasts(store_id, menu_id, mv_id, by_offset: dict[int, float], cold=False):
    """{오늘부터 며칠 뒤: 예측 판매량}"""
    db = TestingSession()
    try:
        for offset, qty in by_offset.items():
            db.add(Forecast(
                store_id=store_id,
                menu_id=menu_id,
                model_version_id=mv_id,
                target_date=today_kst() + timedelta(days=offset),
                predicted_qty=Decimal(str(qty)),
                is_cold_start=cold,
            ))
        db.commit()
    finally:
        db.close()


def generate(client, headers):
    res = client.post(GENERATE_URL, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def setup_bean(client, headers, stock=500, **fields):
    """원두(g): 1kg 봉지, 안전재고 200, 리드타임 1 + 발주주기 2 = 3일. 아메리카노 = 원두 18g."""
    params = {"pack_size": 1000, "safety_stock": 200, "lead_time": 1, "order_cycle_days": 2, **fields}
    bean = create_product(client, headers, "원두", "g", **params)
    if stock:
        receive(client, headers, bean, stock)
    americano = create_menu(client, headers, "아메리카노", [{"product_id": bean, "quantity": 18}])
    return bean, americano


# ---------- 계산 ----------

def test_generate_calculates_suggested_quantity(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=500)
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 10, 1: 20, 2: 30, 3: 100})  # 3일째(offset 3)는 기간 밖

    body = generate(client, headers)
    assert body["created"] is True and body["skipped_menus"] == []

    item = body["draft"]["items"][0]
    # 수요 = (10+20+30) × 18 = 1080, 부족분 = 1080 + 200 - 500 - 0 = 780 → 1kg 봉지로 올림 = 1000
    assert item["product_id"] == bean
    assert item["forecast_qty"] == 1080
    assert item["safety_stock"] == 200
    assert item["current_stock"] == 500
    assert item["incoming_qty"] == 0
    assert item["suggested_quantity"] == 1000
    assert item["adjusted_quantity"] is None

    explanation = item["explanation"]
    assert explanation["cold_start"] is False
    factors = {f["feature"]: f["effect"] for f in explanation["factors"]}
    assert factors["menu:아메리카노"] == 1080
    assert factors["safety_stock"] == 200
    assert factors["current_stock"] == -500
    assert factors["rounding"] == 220  # 780 → 1000


def test_generate_after_sales_shortage_uses_zero_stock(client):
    """판매 업로드로 재고가 0으로 맞춰진 뒤(#185)에도 초안 계산이 정상"""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=100)
    csv_text = "sale_date,menu_name,quantity\n2026-11-01,아메리카노,10\n"  # 원두 180g > 재고 100g
    res = client.post("/api/v1/sales/upload", files={"file": ("s.csv", csv_text.encode(), "text/csv")}, headers=headers)
    assert res.status_code == 200 and res.json()["saved"] is True
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 10, 1: 20, 2: 30})

    item = generate(client, headers)["draft"]["items"][0]
    # 수요 1080 + 안전재고 200 − 재고 0 = 1280 → 1kg 봉지 2개
    assert item["current_stock"] == 0
    assert item["suggested_quantity"] == 2000


def test_incoming_orders_reduce_shortage(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=500, supplier_id=default_supplier_id(client, headers))
    # 입고 예정: 더미 초안(첫 품목 10) 승인 → ORDERED 10g
    dummy = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    client.post(f"/api/v1/order-drafts/{dummy}/approve", headers=headers)

    add_forecasts(store_id, americano, model_version(), {0: 10, 1: 20, 2: 30})
    item = generate(client, headers)["draft"]["items"][0]
    assert item["incoming_qty"] == 10
    assert {f["feature"] for f in item["explanation"]["factors"]} >= {"incoming"}


def test_only_active_model_version_is_used(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=500)
    add_forecasts(store_id, americano, model_version("old", active=False), {0: 1000})

    body = generate(client, headers)
    # 활성 버전 예측이 없으니 수요 0 → 안전재고(200) < 재고(500) 라 부족 없음
    assert body["draft"] is None and body["created"] is False
    assert body["skipped_menus"] == [{"menu_id": americano, "menu_name": "아메리카노"}]


def test_menu_without_forecast_is_skipped(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=0)
    latte = create_menu(client, headers, "카페라떼", [{"product_id": bean, "quantity": 18}])
    add_forecasts(store_id, americano, model_version(), {0: 10})

    body = generate(client, headers)
    assert body["skipped_menus"] == [{"menu_id": latte, "menu_name": "카페라떼"}]
    assert body["draft"]["items"][0]["forecast_qty"] == 180  # 아메리카노만 반영


def test_safety_stock_alone_can_create_item(client):
    """예측이 없어도 재고가 안전재고보다 적으면 채운다."""
    headers = owner_with_store(client)
    create_product(client, headers, "컵", "ea", safety_stock=50)

    item = generate(client, headers)["draft"]["items"][0]
    assert item["forecast_qty"] == 0 and item["suggested_quantity"] == 50


def test_rounding_without_pack_size(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    cup = create_product(client, headers, "컵", "ea")
    syrup = create_product(client, headers, "시럽", "ml")
    menu = create_menu(client, headers, "라떼", [{"product_id": cup, "quantity": 1}, {"product_id": syrup, "quantity": 7.5}])
    add_forecasts(store_id, menu, model_version(), {0: 2.5})  # 기간 = 1 + 1 = 2일, 오늘만 예측

    items = {i["product_id"]: i for i in generate(client, headers)["draft"]["items"]}
    assert items[cup]["suggested_quantity"] == 3        # 2.5개 → 정수로 올림
    assert items[syrup]["suggested_quantity"] == 18.75  # 2.5 × 7.5 = 18.75 ml 그대로


def test_cold_start_flag(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=0)
    add_forecasts(store_id, americano, model_version(), {0: 10}, cold=True)

    assert generate(client, headers)["draft"]["items"][0]["explanation"]["cold_start"] is True


def test_deleted_product_and_menu_are_ignored(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=0)
    add_forecasts(store_id, americano, model_version(), {0: 10})
    client.delete(f"/api/v1/menus/{americano}", headers=headers)
    client.delete(f"/api/v1/products/{bean}", headers=headers)

    body = generate(client, headers)
    assert body["draft"] is None and body["skipped_menus"] == []


# ---------- 같은 날 다시 실행 ----------

def test_regenerate_updates_same_pending_draft_and_keeps_adjusted(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=500)
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 10, 1: 20, 2: 30})

    first = generate(client, headers)["draft"]
    item_id = first["items"][0]["id"]
    client.patch(f"/api/v1/order-drafts/{first['id']}/items/{item_id}", json={"adjusted_quantity": 2000}, headers=headers)

    add_forecasts(store_id, americano, model_version("v2", active=False), {0: 999})  # 비활성 버전은 무시
    receive(client, headers, bean, 100)  # 재고 600 으로 변경
    body = generate(client, headers)

    assert body["created"] is False
    draft = body["draft"]
    assert draft["id"] == first["id"]
    assert len(client.get("/api/v1/order-drafts/?status=PENDING", headers=headers).json()) == 1
    item = draft["items"][0]
    assert item["id"] == item_id
    assert item["current_stock"] == 600       # 근거는 갱신
    # 재고 600 → 부족분 680 → 여전히 1000 추천. 추천이 그대로라 사장님 수정값 유지 (#78)
    assert item["suggested_quantity"] == 1000
    assert item["adjusted_quantity"] == 2000
    assert item["adjusted_base_quantity"] == 1000
    assert item["adjustment_reset"] is False
    assert body["reset_item_ids"] == []


def test_regenerate_removes_items_no_longer_short(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=0)
    add_forecasts(store_id, americano, model_version(), {0: 10})
    draft_id = generate(client, headers)["draft"]["id"]

    receive(client, headers, bean, 5000)
    body = generate(client, headers)
    assert body["draft"]["id"] == draft_id and body["draft"]["items"] == []


def test_new_draft_when_today_draft_is_not_pending(client):
    """오늘 초안이 이미 처리(반려)됐으면 갱신하지 않고 새로 만든다."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    bean, americano = setup_bean(client, headers, stock=0)
    add_forecasts(store_id, americano, model_version(), {0: 10})

    first = generate(client, headers)["draft"]["id"]
    client.post(f"/api/v1/order-drafts/{first}/reject", headers=headers)
    body = generate(client, headers)
    assert body["created"] is True and body["draft"]["id"] != first


def test_nothing_to_order(client):
    headers = owner_with_store(client)
    create_product(client, headers, "원두", "g")  # 안전재고 0, 예측 없음

    body = generate(client, headers)
    assert body == {
        "message": "부족한 재료가 없어 초안을 만들지 않았습니다.",
        "created": False,
        "draft": None,
        "skipped_menus": [],
        "reset_item_ids": [],
        "expired_draft_ids": [],
        "warnings": [],
    }


# ---------- 매장 분리 · 인증 ----------

def test_generate_uses_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    b_store = store_id_of(client, b)
    _, b_menu = setup_bean(client, b, stock=0)
    add_forecasts(b_store, b_menu, model_version(), {0: 10})

    assert generate(client, a)["draft"] is None
    assert generate(client, b)["draft"]["items"]


def test_generate_requires_token(client):
    assert client.post(GENERATE_URL).status_code == 401