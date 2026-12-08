"""신규 매장·신메뉴 콜드스타트 (#143): 판매 기록 14일 미만 메뉴는 같은 분류 최근 평균으로 초안에 들어간다."""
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


def menu(client, headers, name, category, bean, grams):
    return create_menu(client, headers, name, category, [{"product_id": bean, "quantity": grams}])


def bean_item(body, bean):
    return {i["product_id"]: i for i in body["draft"]["items"]}[bean]


def factor(item, feature):
    return next(f for f in item["explanation"]["factors"] if f["feature"] == feature)


def test_new_menu_uses_category_average(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    latte = menu(client, headers, "카페라떼", "커피", bean, 18)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    add_sales(store_id, americano, past(14), 30)
    add_sales(store_id, americano, [0], 1000)  # 오늘 판매는 평균에 안 씀 (기록 날짜 수에는 들어감)
    add_sales(store_id, latte, past(14), 10)
    add_sales(store_id, new, past(3), 5)       # 3일만 팔림 → 콜드스타트
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 30, 1: 30, 2: 30})
    add_forecasts(store_id, latte, mv, {0: 10, 1: 10, 2: 10})

    body = generate(client, headers)
    assert body["skipped_menus"] == []  # 예측이 없던 신메뉴도 빠지지 않음
    item = bean_item(body, bean)
    # 커피 평균 = (30×14 + 10×14) ÷ (14일 × 2개) = 20/일 → 신메뉴 20 × 3일 × 10g = 600
    # 아메리카노 90 × 18 = 1620, 라떼 30 × 18 = 540 (AI 예측 그대로)
    assert item["forecast_qty"] == 2760

    explanation = item["explanation"]
    assert explanation["cold_start"] is True
    [basis] = explanation["cold_start_basis"]
    assert basis == {
        "menu_id": new,
        "menu_name": "신메뉴",
        "category": "커피",
        "history_days": 3,
        "period_from": day(-14),
        "period_to": day(-1),
        "sales_days": 14,
        "menu_count": 2,
        "daily_qty": 20,
    }
    new_factor = factor(item, "menu:신메뉴")
    assert new_factor["effect"] == 600 and "커피 분류 평균" in new_factor["label"]
    assert "분류 평균" not in factor(item, "menu:아메리카노")["label"]
    assert explanation["model"]["name"] == "menu_demand"  # AI 예측을 쓴 메뉴의 모델


def test_cold_menu_ignores_ai_forecast(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    add_sales(store_id, americano, past(14), 20)
    add_forecasts(store_id, new, model_version(), {0: 100, 1: 100, 2: 100})  # 기록이 짧은 메뉴의 AI 예측

    item = bean_item(generate(client, headers), bean)
    assert item["forecast_qty"] == 600  # 20 × 3일 × 10g (AI 예측 100 대신)
    assert item["explanation"]["model"] is None  # AI 예측을 쓴 메뉴 없음


def test_thirteen_days_is_cold_fourteen_is_not(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    latte = menu(client, headers, "카페라떼", "커피", bean, 18)
    add_sales(store_id, americano, past(13), 30)  # 13일 → 콜드스타트
    add_sales(store_id, latte, past(14), 10)      # 14일 → AI 예측
    mv = model_version()
    add_forecasts(store_id, americano, mv, {0: 50})
    add_forecasts(store_id, latte, mv, {0: 7})

    item = bean_item(generate(client, headers), bean)
    # 아메리카노 = 라떼 평균 140 ÷ (14일 × 1개) = 10/일 × 3일 × 18 = 540, 라떼 7 × 18 = 126
    assert item["forecast_qty"] == 666
    [basis] = item["explanation"]["cold_start_basis"]
    assert basis["menu_name"] == "아메리카노" and basis["history_days"] == 13 and basis["menu_count"] == 1


def test_menu_with_enough_history_keeps_ai_forecast(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    latte = menu(client, headers, "카페라떼", "커피", bean, 18)
    add_sales(store_id, americano, range(-13, 1), 30)  # 어제까지 13일 + 오늘 = 14일 → 콜드스타트 아님
    add_sales(store_id, latte, past(14), 10)
    add_forecasts(store_id, americano, model_version(), {0: 10})

    item = bean_item(generate(client, headers), bean)
    assert item["forecast_qty"] == 180
    assert item["explanation"]["cold_start"] is False
    assert item["explanation"]["cold_start_basis"] == []


def test_new_store_divides_by_its_sales_days(client):
    """문 연 지 5일 된 매장: 14 가 아니라 판매 기록이 있는 5일로 나눈다."""
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    new = menu(client, headers, "신메뉴", "커피", bean, 10)
    add_sales(store_id, americano, past(5), 20)

    body = generate(client, headers)
    item = bean_item(body, bean)
    [basis] = item["explanation"]["cold_start_basis"]
    assert basis["menu_id"] == new and basis["sales_days"] == 5 and basis["daily_qty"] == 20
    assert item["forecast_qty"] == 600  # 신메뉴 20 × 3일 × 10g
    # 아메리카노도 5일뿐이지만 같은 분류에 평균 낼 다른 메뉴 판매가 없음 → 예측 없음 → skipped
    assert body["skipped_menus"] == [{"menu_id": americano, "menu_name": "아메리카노"}]


def test_no_category_or_no_peer_sales_is_skipped(client):
    headers, store_id, bean = setup(client)
    americano = menu(client, headers, "아메리카노", "커피", bean, 18)
    cake = menu(client, headers, "케이크", "디저트", bean, 5)  # 디저트는 다른 메뉴가 없음
    no_category = create_menu(client, headers, "분류없음", None, [{"product_id": bean, "quantity": 5}])
    add_sales(store_id, americano, past(14), 20)
    add_forecasts(store_id, americano, model_version(), {0: 10})

    body = generate(client, headers)
    assert {m["menu_id"] for m in body["skipped_menus"]} == {cake, no_category}
    item = bean_item(body, bean)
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