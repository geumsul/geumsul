"""매장 일정 (#141): 등록·조회·삭제 API + 발주 초안 반영 (휴무 → 행사 배율 → 단체 주문)."""
from datetime import timedelta

import pytest

from app.services.dashboard_service import today_kst
from tests.test_draft_generate import add_forecasts, create_product, generate, model_version, store_id_of
from tests.utils import owner_with_store

URL = "/api/v1/store-events/"


def day(offset: int) -> str:
    """오늘(한국 시간)부터 offset 일 뒤 날짜 문자열"""
    return (today_kst() + timedelta(days=offset)).isoformat()


def create_menu(client, headers, name, category, recipe) -> int:
    body = {"name": name, "price": 4500, "category": category, "recipe": recipe}
    res = client.post("/api/v1/menus/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def create_event(client, headers, **body) -> dict:
    res = client.post(URL, json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def setup_cafe(client, email="owner@geumsul.com"):
    """원두(g)·우유(ml), 기간 3일(리드타임 1 + 발주주기 2), 안전재고·재고 0.
    아메리카노(커피) = 원두 18g / 카페라떼(커피) = 원두 18g + 우유 200ml
    """
    headers = owner_with_store(client, email=email)
    store_id = store_id_of(client, headers)
    bean = create_product(client, headers, "원두", "g", lead_time=1, order_cycle_days=2)
    milk = create_product(client, headers, "우유", "ml", lead_time=1, order_cycle_days=2)
    americano = create_menu(client, headers, "아메리카노", "커피", [{"product_id": bean, "quantity": 18}])
    latte = create_menu(
        client, headers, "카페라떼", "커피",
        [{"product_id": bean, "quantity": 18}, {"product_id": milk, "quantity": 200}],
    )
    return headers, store_id, bean, milk, americano, latte


def items_by_product(body) -> dict:
    return {i["product_id"]: i for i in body["draft"]["items"]}


def event_factors(item) -> list[dict]:
    return [f for f in item["explanation"]["factors"] if f["feature"].startswith("event:")]


# ---------- 등록 · 조회 · 삭제 ----------

def test_create_list_delete(client):
    headers, *_ = setup_cafe(client)

    group = create_event(
        client, headers, event_date=day(2), event_type="GROUP_ORDER", category="커피", quantity=30, memo=" 단체 "
    )
    assert group["event_type"] == "GROUP_ORDER"
    assert (group["category"], group["quantity"], group["multiplier"], group["memo"]) == ("커피", 30, None, "단체")
    closed = create_event(client, headers, event_date=day(1), event_type="CLOSED")
    event = create_event(client, headers, event_date=day(5), event_type="EVENT", category="커피", multiplier=1.5)
    assert event["multiplier"] == 1.5

    listed = client.get(URL, headers=headers).json()
    assert [e["id"] for e in listed] == [closed["id"], group["id"], event["id"]]  # 날짜순

    ranged = client.get(f"{URL}?from={day(1)}&to={day(2)}", headers=headers).json()
    assert [e["id"] for e in ranged] == [closed["id"], group["id"]]  # 양 끝 포함

    assert client.delete(f"{URL}{group['id']}", headers=headers).status_code == 200
    assert [e["id"] for e in client.get(URL, headers=headers).json()] == [closed["id"], event["id"]]
    assert client.delete(f"{URL}{group['id']}", headers=headers).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"event_type": "GROUP_ORDER", "category": "커피"},                          # 수량 없음
        {"event_type": "GROUP_ORDER", "category": "커피", "quantity": 0},            # 수량 0
        {"event_type": "GROUP_ORDER", "category": "커피", "quantity": 10, "multiplier": 2},
        {"event_type": "GROUP_ORDER", "quantity": 10},                                # 분류 없음
        {"event_type": "EVENT", "category": "커피"},                                  # 배율 없음
        {"event_type": "EVENT", "category": "커피", "multiplier": 0},
        {"event_type": "EVENT", "category": "커피", "multiplier": 1.5, "quantity": 3},
        {"event_type": "CLOSED", "category": "커피"},                                 # 휴무는 매장 전체
        {"event_type": "CLOSED", "quantity": 3},
        {"event_type": "WRONG"},
    ],
)
def test_validation_by_type(client, body):
    headers, *_ = setup_cafe(client)
    res = client.post(URL, json={"event_date": day(1), **body}, headers=headers)
    assert res.status_code == 422, res.text


def test_unknown_category_is_rejected(client):
    headers, *_ = setup_cafe(client)
    res = client.post(
        URL, json={"event_date": day(1), "event_type": "GROUP_ORDER", "category": "디저트", "quantity": 5}, headers=headers
    )
    assert res.status_code == 400
    assert "디저트" in res.json()["detail"]


def test_from_after_to_is_400(client):
    headers, *_ = setup_cafe(client)
    assert client.get(f"{URL}?from={day(3)}&to={day(1)}", headers=headers).status_code == 400


def test_events_only_my_store(client):
    a, *_ = setup_cafe(client, email="a@geumsul.com")
    b, *_ = setup_cafe(client, email="b@geumsul.com")
    event = create_event(client, a, event_date=day(1), event_type="CLOSED")

    assert client.get(URL, headers=b).json() == []
    assert client.delete(f"{URL}{event['id']}", headers=b).status_code == 404
    assert len(client.get(URL, headers=a).json()) == 1


def test_store_events_require_token(client):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json={"event_date": day(1), "event_type": "CLOSED"}).status_code == 401


# ---------- 초안 반영 ----------

def test_group_order_is_split_by_forecast_ratio(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 10, 2: 30})
    add_forecasts(store_id, latte, mv, {2: 10})
    create_event(client, headers, event_date=day(2), event_type="GROUP_ORDER", category="커피", quantity=40)

    body = generate(client, headers)
    assert body["warnings"] == []  # 모두 반영됨
    items = items_by_product(body)
    # 2일째 커피 예측 30:10 → 단체 40 을 30:10 으로 나눔 (아메리카노 +30, 라떼 +10)
    # 원두: 원래 (40 + 10) × 18 = 900, 단체 (30 + 10) × 18 = 720 → 1620
    assert items[bean]["forecast_qty"] == 1620
    [factor] = event_factors(items[bean])
    assert factor["event_type"] == "GROUP_ORDER" and factor["event_date"] == day(2) and factor["category"] == "커피"
    assert factor["menu_qty"] == 40 and factor["effect"] == 720
    assert "단체 주문" in factor["label"]
    menu_effects = {f["feature"]: f["effect"] for f in items[bean]["explanation"]["factors"]}
    assert menu_effects["menu:아메리카노"] == 720 and menu_effects["menu:카페라떼"] == 180  # 원래 예측 그대로

    # 우유: 라떼 원래 10 × 200 = 2000 + 단체 10 × 200 = 2000
    assert items[milk]["forecast_qty"] == 4000
    [milk_factor] = event_factors(items[milk])
    assert milk_factor["menu_qty"] == 10 and milk_factor["effect"] == 2000


def test_group_order_without_forecast_is_split_equally(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)  # 예측 없음
    create_event(client, headers, event_date=day(0), event_type="GROUP_ORDER", category="커피", quantity=10)

    body = generate(client, headers)
    items = items_by_product(body)
    assert items[bean]["forecast_qty"] == 180   # (5 + 5) × 18
    assert items[milk]["forecast_qty"] == 1000  # 라떼 5 × 200
    assert {m["menu_id"] for m in body["skipped_menus"]} == {americano, latte}  # AI 예측은 없음


def test_event_multiplier_and_multiple_events_multiply(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    add_forecasts(store_id, americano, model_version(), {0: 10})
    create_event(client, headers, event_date=day(0), event_type="EVENT", category="커피", multiplier=1.5)

    item = items_by_product(generate(client, headers))[bean]
    assert item["forecast_qty"] == 270  # 10 × 1.5 × 18
    [factor] = event_factors(item)
    assert factor["event_type"] == "EVENT" and factor["menu_qty"] == 5 and factor["effect"] == 90

    create_event(client, headers, event_date=day(0), event_type="EVENT", category="커피", multiplier=2)
    item = items_by_product(generate(client, headers))[bean]
    assert item["forecast_qty"] == 540  # 10 × 1.5 × 2 × 18


def test_closed_day_zeroes_forecast_and_warns_about_other_events(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    add_forecasts(store_id, americano, model_version(), {0: 10, 1: 20})
    closed = create_event(client, headers, event_date=day(1), event_type="CLOSED")
    group = create_event(client, headers, event_date=day(1), event_type="GROUP_ORDER", category="커피", quantity=50)
    event = create_event(client, headers, event_date=day(1), event_type="EVENT", category="커피", multiplier=2)

    body = generate(client, headers)
    item = items_by_product(body)[bean]
    assert item["forecast_qty"] == 180  # 1일째 휴무 → 10 × 18 만
    [factor] = event_factors(item)  # 휴무인 날의 단체 주문·행사는 반영 안 함
    assert factor["event_type"] == "CLOSED" and factor["category"] is None
    assert factor["menu_qty"] == -20 and factor["effect"] == -360
    assert "휴무" in factor["label"]

    # 사장님이 날짜를 잘못 넣었을 수 있으니 경고
    [warning] = body["warnings"]
    assert warning["code"] == "EVENT_ON_CLOSED_DAY"
    assert warning["event_date"] == day(1)
    assert warning["event_ids"] == sorted([closed["id"], group["id"], event["id"]])
    assert "단체 주문 1건·행사 1건" in warning["message"]
    assert "확인이 필요한 일정이 1건" in body["message"]


def test_closed_day_warning_even_when_nothing_to_order(client):
    headers, *_ = setup_cafe(client)  # 예측 없음 → 휴무일 단체 주문은 무시되어 만들 게 없음
    create_event(client, headers, event_date=day(0), event_type="CLOSED")
    create_event(client, headers, event_date=day(0), event_type="GROUP_ORDER", category="커피", quantity=10)

    body = generate(client, headers)
    assert body["draft"] is None
    [warning] = body["warnings"]
    assert warning["code"] == "EVENT_ON_CLOSED_DAY" and "단체 주문 1건" in warning["message"]


def test_closed_day_alone_has_no_warning(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    add_forecasts(store_id, americano, model_version(), {0: 10})
    create_event(client, headers, event_date=day(1), event_type="CLOSED")
    create_event(client, headers, event_date=day(2), event_type="GROUP_ORDER", category="커피", quantity=10)  # 다른 날

    assert generate(client, headers)["warnings"] == []


def test_events_outside_period_or_other_store_are_ignored(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    add_forecasts(store_id, americano, model_version(), {0: 10})
    create_event(client, headers, event_date=day(5), event_type="GROUP_ORDER", category="커피", quantity=100)  # 기간 밖
    other, *_ = setup_cafe(client, email="other@geumsul.com")
    create_event(client, other, event_date=day(0), event_type="CLOSED")  # 다른 매장 휴무

    body = generate(client, headers)
    item = items_by_product(body)[bean]
    assert item["forecast_qty"] == 180
    assert event_factors(item) == []
    [warning] = body["warnings"]  # 기간 밖 일정은 알려 줌, 다른 매장 일정은 안 보임
    assert warning["reason"] == "OUT_OF_PERIOD" and warning["event_date"] == day(5)


# ---------- 반영 안 된 일정 경고 (#155 후속) ----------

def test_event_without_forecast_warns_not_applied(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    add_forecasts(store_id, americano, model_version(), {0: 10})
    event = create_event(client, headers, event_date=day(1), event_type="EVENT", category="커피", multiplier=2)

    body = generate(client, headers)
    assert items_by_product(body)[bean]["forecast_qty"] == 180  # 1일째 예측이 없어 배율을 곱할 값이 없음
    [warning] = body["warnings"]
    assert warning["code"] == "EVENT_NOT_APPLIED" and warning["reason"] == "NO_FORECAST"
    assert warning["event_date"] == day(1) and warning["event_ids"] == [event["id"]]
    assert "행사 ×2 (커피)" in warning["message"] and "반영되지 않았습니다" in warning["message"]
    assert "확인이 필요한 일정이 1건" in body["message"]


def test_group_order_without_forecast_is_applied_so_no_warning(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    create_event(client, headers, event_date=day(1), event_type="GROUP_ORDER", category="커피", quantity=10)

    assert generate(client, headers)["warnings"] == []  # 예측이 없어도 똑같이 나눠서 반영


def test_event_for_deleted_menus_warns_no_menu(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)
    group = create_event(client, headers, event_date=day(1), event_type="GROUP_ORDER", category="커피", quantity=10)
    client.delete(f"/api/v1/menus/{americano}", headers=headers)
    client.delete(f"/api/v1/menus/{latte}", headers=headers)

    body = generate(client, headers)
    assert body["draft"] is None  # 반영할 메뉴가 없어 만들 것도 없음
    [warning] = body["warnings"]
    assert warning["reason"] == "NO_MENU" and warning["event_ids"] == [group["id"]]
    assert warning["event_date"] == day(1)
    assert "단체 주문 10개 (커피)" in warning["message"]


def test_events_after_period_warn_out_of_period(client):
    headers, store_id, bean, milk, americano, latte = setup_cafe(client)  # 기간 3일: 오늘 ~ 2일째
    add_forecasts(store_id, americano, model_version(), {0: 10})
    a = create_event(client, headers, event_date=day(5), event_type="GROUP_ORDER", category="커피", quantity=10)
    b = create_event(client, headers, event_date=day(7), event_type="EVENT", category="커피", multiplier=1.5)
    create_event(client, headers, event_date=day(6), event_type="CLOSED")  # 휴무는 반영 안 돼도 알릴 필요 없음

    warnings = generate(client, headers)["warnings"]
    assert [(w["code"], w["reason"]) for w in warnings] == [("EVENT_NOT_APPLIED", "OUT_OF_PERIOD")] * 2
    assert [(w["event_date"], w["event_ids"]) for w in warnings] == [(day(5), [a["id"]]), (day(7), [b["id"]])]
    assert "단체 주문 10개 (커피)" in warnings[0]["message"] and "초안 기간" in warnings[0]["message"]
    assert "행사 ×1.5 (커피)" in warnings[1]["message"]