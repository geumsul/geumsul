"""신규 매장·신메뉴 콜드스타트 (#143).

판매 기록 14일 미만 메뉴는 AI 예측 대신 최근 판매로 계산한다.
자기 판매가 있으면 자기 평균, 판매가 아예 없는 신메뉴만 같은 분류 평균.
"""
from datetime import timedelta
from decimal import Decimal

from app.models.sale import Sale
from app.services.dashboard_service import today_kst
from tests.conftest import TestingSession
from tests.test_draft_generate import add_forecasts, create_product, generate, model_version, store_id_of
from tests.test_store_events import create_menu, day
from tests.utils import owner_with_store


def add_sales(store_id, menu_id, offsets, qty):
    """오늘부터 offset 일 뒤(음수 = 과거)마다 판매 qty 개"""
    with TestingSession() as db:
        for offset in offsets:
            db.add(Sale(
                store_id=store_id,
                menu_id=menu_id,
                sale_date=today_kst() + timedelta(days=offset),
                quantity=Decimal(str(qty)),
                revenue=0,
            ))
        db.commit()


def past(n: int) -> range:
    """어제부터 n 일 (−n ~ −1)"""
    return range(-n, 0)


def setup(client, email="owner@geumsul.com"):
    """원두(g) 기간 3일(리드타임 1 + 발주주기 2), 안전재고·재고 0."""
    headers = owner_with_store(client, email=email)
    store_id = store_id_of(client, headers)
    bean = create_product(client, headers, "원두", "g", lead_time=1, order_cycle_days=2)
    return headers, store_id, bean


def menu(client, headers, name, category, product, amount):
    return create_menu(client, headers, name, category, [{"product_id": product, "quantity": amount}])


def item_of(body, product):
    return {i["product_id"]: i for i in body["draft"]["items"]}[product]


def factor(item, feature):
    return next(f for f in item["explanation"]["factors"] if f["feature"] == feature)


# ---------- 자기 평균 ----------

def test_new_store_menus_use_their_own_average(client):
    """신규 매장(5일): 아메리카노 100잔·라떼 10잔이 분류 평균으로 섞이지 않고 각자 평균으로 들어간다."""
    headers, store_id, bean = setup(client)
    milk = create_product(client, headers, "우유", "ml", lead_time=1, order_cycle_days=2)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    latte = menu(client, headers, "카페라떼", "커피", milk, 200)
    add_sales(store_id, americano, past(5), 100)
    add_sales(store_id, latte, past(5), 10)

    body = generate(client, headers)
    assert body["skipped_menus"] == []
    bean_item, milk_item = item_of(body, bean), item_of(body, milk)
    assert bean_item["forecast_qty"] == 5400   # 100 × 3일 × 18g
    assert milk_item["forecast_qty"] == 6000   # 10 × 3일 × 200ml

    [basis] = bean_item["explanation"]["cold_start_basis"]
    assert basis == {
        "menu_id": americano,
        "menu_name": "아메리카노",
        "method": "OWN_AVERAGE",
        "category": "커피",
        "history_days": 5,
        "period_from": day(-5),
        "period_to": day(-1),
        "sales_days": 5,
        "menu_count": 1,
        "daily_qty": 100,
    }
    assert bean_item["explanation"]["cold_start"] is True
    assert "최근 판매 평균" in factor(bean_item, "menu:아메리카노")["label"]
    [milk_basis] = milk_item["explanation"]["cold_start_basis"]
    assert milk_basis["method"] == "OWN_AVERAGE" and milk_basis["daily_qty"] == 10


def test_own_average_counts_from_first_sale_day(client):
    """나온 지 3일 된 메뉴는 14일이 아니라 첫 판매일부터의 매장 판매일(3일)로 나눈다. 안 팔린 날은 0."""
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    add_sales(store_id, americano, range(-14, 1), 30)  # 14일 넘게 팔림 → AI 예측 대상 (예측 없음 → skipped)
    add_sales(store_id, new, [-3], 6)
    add_sales(store_id, new, [-1], 3)                  # 2일 전은 안 팔림

    body = generate(client, headers)
    item = item_of(body, bean)
    assert item["forecast_qty"] == 90  # (6 + 3) ÷ 3일 = 3/일 × 3일 × 10g
    [basis] = item["explanation"]["cold_start_basis"]
    assert (basis["method"], basis["period_from"], basis["sales_days"], basis["daily_qty"]) == (
        "OWN_AVERAGE", day(-3), 3, 3
    )


def test_single_menu_category_uses_own_average(client):
    """신규 매장에서 분류에 메뉴가 1개뿐이어도 자기 판매가 있으면 skipped 되지 않고 자기 평균."""
    headers, store_id, bean = setup(client)
    cake = menu(client, headers, "케이크", "디저트", bean, 5)  # 디저트 메뉴는 이것 하나
    add_sales(store_id, cake, past(5), 8)

    body = generate(client, headers)
    assert body["skipped_menus"] == []
    item = item_of(body, bean)
    assert item["forecast_qty"] == 120  # 8 × 3일 × 5g
    [basis] = item["explanation"]["cold_start_basis"]
    assert (basis["method"], basis["category"], basis["daily_qty"]) == ("OWN_AVERAGE", "디저트", 8)
    assert "최근 판매 평균" in factor(item, "menu:케이크")["label"]


def test_own_average_without_category(client):
    headers, store_id, bean = setup(client)
    no_category = create_menu(client, headers, "분류없음", None, [{"product_id": bean, "quantity": 5}])
    add_sales(store_id, no_category, past(2), 4)

    item = item_of(generate(client, headers), bean)
    assert item["forecast_qty"] == 60  # 4 × 3일 × 5g
    [basis] = item["explanation"]["cold_start_basis"]
    assert basis["method"] == "OWN_AVERAGE" and basis["category"] is None


# ---------- 분류 평균 (판매가 아예 없는 신메뉴) ----------

def test_menu_without_sales_uses_category_average(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    latte = menu(client, headers, "카페라떼", "커피", bean, 18)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    add_sales(store_id, americano, past(14), 30)
    add_sales(store_id, americano, [0], 1000)  # 오늘 판매는 평균에 안 씀 (기록 날짜 수에는 들어감)
    add_sales(store_id, latte, past(14), 10)
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 30, 1: 30, 2: 30})
    add_forecasts(store_id, latte, mv, {0: 10, 1: 10, 2: 10})

    body = generate(client, headers)
    assert body["skipped_menus"] == []  # 예측이 없던 신메뉴도 빠지지 않음
    item = item_of(body, bean)
    # 커피 평균 = (30×14 + 10×14) ÷ (14일 × 2개) = 20/일 → 신메뉴 20 × 3일 × 10g = 600
    # 아메리카노 90 × 18 = 1620, 라떼 30 × 18 = 540 (14일 이상 → AI 예측 그대로)
    assert item["forecast_qty"] == 2760

    explanation = item["explanation"]
    assert explanation["cold_start"] is True
    [basis] = explanation["cold_start_basis"]
    assert basis == {
        "menu_id": new,
        "menu_name": "신메뉴",
        "method": "CATEGORY_AVERAGE",
        "category": "커피",
        "history_days": 0,
        "period_from": day(-14),
        "period_to": day(-1),
        "sales_days": 14,
        "menu_count": 2,
        "daily_qty": 20,
    }
    new_factor = factor(item, "menu:신메뉴")
    assert new_factor["effect"] == 600 and "커피 분류 평균" in new_factor["label"]
    assert "평균" not in factor(item, "menu:아메리카노")["label"]
    assert explanation["model"]["name"] == "menu_demand"  # AI 예측을 쓴 메뉴의 모델


def test_new_store_new_menu_uses_category_average(client):
    """신규 매장(5일)에 판매 없는 신메뉴: 같은 분류 메뉴들의 5일 평균."""
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    latte = menu(client, headers, "카페라떼", "커피", bean, 18)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    add_sales(store_id, americano, past(5), 100)
    add_sales(store_id, latte, past(5), 10)

    item = item_of(generate(client, headers), bean)
    basis = {b["menu_id"]: b for b in item["explanation"]["cold_start_basis"]}
    assert basis[new]["method"] == "CATEGORY_AVERAGE"
    assert basis[new]["daily_qty"] == 55  # (500 + 50) ÷ (5일 × 2개)
    assert basis[americano]["method"] == "OWN_AVERAGE" and basis[americano]["daily_qty"] == 100
    assert basis[latte]["method"] == "OWN_AVERAGE" and basis[latte]["daily_qty"] == 10
    assert item["forecast_qty"] == 7590  # (100 + 10) × 3 × 18 + 55 × 3 × 10


# ---------- AI 예측과의 관계 · 대상 판정 ----------

def test_cold_menu_ignores_ai_forecast(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    add_sales(store_id, americano, range(-14, 1), 20)
    add_forecasts(store_id, new, model_version(), {0: 100, 1: 100, 2: 100})  # 기록이 짧은 메뉴의 AI 예측

    item = item_of(generate(client, headers), bean)
    assert item["forecast_qty"] == 600  # 분류 평균 20 × 3일 × 10g (AI 예측 100 대신)
    assert item["explanation"]["model"] is None  # AI 예측을 쓴 메뉴 없음


def test_thirteen_days_is_cold_fourteen_is_not(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    latte = menu(client, headers, "카페라떼", "커피", bean, 18)
    add_sales(store_id, americano, past(13), 30)  # 13일 → 콜드스타트 (자기 평균)
    add_sales(store_id, latte, past(14), 10)      # 14일 → AI 예측
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 50})
    add_forecasts(store_id, latte, mv, {0: 7})

    item = item_of(generate(client, headers), bean)
    # 아메리카노 자기 평균 30 × 3일 × 18 = 1620, 라떼 7 × 18 = 126
    assert item["forecast_qty"] == 1746
    [basis] = item["explanation"]["cold_start_basis"]
    assert (basis["menu_name"], basis["method"], basis["history_days"], basis["daily_qty"]) == (
        "아메리카노", "OWN_AVERAGE", 13, 30
    )


def test_menu_with_enough_history_keeps_ai_forecast(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    add_sales(store_id, americano, range(-13, 1), 30)  # 어제까지 13일 + 오늘 = 14일 → 콜드스타트 아님
    add_forecasts(store_id, americano, model_version(), {0: 10})

    item = item_of(generate(client, headers), bean)
    assert item["forecast_qty"] == 180
    assert item["explanation"]["cold_start"] is False
    assert item["explanation"]["cold_start_basis"] == []


def test_no_sales_and_no_category_data_is_skipped(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    cake = menu(client, headers, "케이크", "디저트", bean, 5)  # 판매 없음 + 디저트에 다른 메뉴 없음
    no_category = create_menu(client, headers, "분류없음", None, [{"product_id": bean, "quantity": 5}])
    add_sales(store_id, americano, range(-14, 1), 20)
    add_forecasts(store_id, americano, model_version(), {0: 10})

    body = generate(client, headers)
    assert {m["menu_id"] for m in body["skipped_menus"]} == {cake, no_category}
    item = item_of(body, bean)
    assert item["forecast_qty"] == 180
    assert item["explanation"]["cold_start_basis"] == []


def test_other_store_sales_are_not_used(client):
    headers, store_id, bean = setup(client)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    other, other_store, other_bean = setup(client, email="other@geumsul.com")
    other_menu = menu(client, other, "아메리카노", "커피", other_bean, 18)
    add_sales(other_store, other_menu, past(14), 50)

    body = generate(client, headers)
    assert body["draft"] is None
    assert body["skipped_menus"] == [{"menu_id": new, "menu_name": "신메뉴"}]