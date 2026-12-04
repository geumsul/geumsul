"""데모 데이터 시드 스크립트 (#74)."""
from collections import defaultdict
from datetime import date

import pytest

from app.models.inventory import InventoryLog
from app.models.menu import Menu
from app.models.order import Order
from app.models.order_draft import OrderDraft
from app.models.product import Product
from app.models.sale import Sale
from app.models.sales_upload import SalesUpload
from app.models.supplier import Supplier
from app.services.dashboard_service import today_kst
from scripts.seed_demo import (
    LEGACY_STORE_NAMES,
    MENUS,
    PRODUCTS,
    SALES_DAYS,
    STORE_NAME,
    SUPPLIERS,
    SeedError,
    build_hourly_sales,
    build_sales,
    main,
    seed_demo,
)
from tests.conftest import TestingSession
from tests.utils import DEFAULT_PASSWORD, auth_headers, owner_with_store

EMAIL = "demo@orderfit.com"  # .test 같은 예약 도메인은 EmailStr 이 거부함
PASSWORD = "demo-pass-1234"
# 패턴 검사용 고정 기준일 (#110). today_kst() 를 쓰면 실행 날짜마다 데이터가 달라져 결과가 바뀐다.
# 시드(RANDOM_SEED)는 seed_demo 에 고정돼 있으므로 날짜까지 고정하면 매번 같은 데이터가 나온다.
FIXED_TODAY = date(2026, 12, 1)


@pytest.fixture()
def db(client):
    """client fixture 가 만든 테이블을 그대로 쓰는 세션."""
    session = TestingSession()
    yield session
    session.close()


def login(client, email: str = EMAIL, password: str = PASSWORD) -> dict:
    res = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def table_counts(db) -> dict:
    models = (Supplier, Product, Menu, Sale, SalesUpload, InventoryLog, OrderDraft, Order)
    return {model.__tablename__: db.query(model).count() for model in models}


def test_seed_creates_demo_store(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    headers = login(client)

    store = client.get("/api/v1/stores/me", headers=headers).json()
    assert store["name"] == STORE_NAME

    assert len(client.get("/api/v1/suppliers/", headers=headers).json()) == len(SUPPLIERS) == 5
    products = client.get("/api/v1/products/", headers=headers).json()
    assert len(products) == len(PRODUCTS) >= 10
    assert all(p["unit_price"] and p["pack_size"] and p["supplier_id"] for p in products)
    assert {p["unit"] for p in products} == {"g", "ml", "ea"}
    assert {p["category"] for p in products} >= {"bean", "dairy", "supply", "bakery"}  # 완제품 납품 품목 포함

    # 메뉴 = 아티제 소분류 6개 (Extra·행사용 제외)
    menus = client.get("/api/v1/menus/", headers=headers).json()
    assert {m["name"] for m in menus} == {"에스프레소 음료", "브레드", "마카롱", "양과자", "홀케이크", "샌드위치"}
    assert len(menus) == len(MENUS) == 6
    assert all(m["recipe"] for m in menus)
    drink = next(m for m in menus if m["name"] == "에스프레소 음료")
    assert len(drink["recipe"]) == 6  # 원두·우유·얼음·컵·뚜껑·빨대


def test_seed_owner_name_is_demo(client, db):
    """화면이 이름 뒤에 "님"을 붙이므로 기본 이름은 "데모" (#92 "데모 사장님님" 버그)."""
    seed_demo(db, EMAIL, PASSWORD)
    assert client.get("/api/v1/users/me", headers=login(client)).json()["name"] == "데모"


def _per_weekday_avg(rows, menu_name, weekend: bool) -> float:
    days = defaultdict(int)
    for day, name, qty in rows:
        if name == menu_name and (day.weekday() >= 5) == weekend:
            days[day] += qty
    return sum(days.values()) / len(days)


def test_seed_sales_follow_weekday_patterns(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    headers = login(client)

    sales = client.get("/api/v1/sales/", headers=headers).json()
    per_day: dict[str, float] = defaultdict(float)
    for sale in sales:
        per_day[sale["sale_date"]] += sale["quantity"]
    today = today_kst()
    assert len(per_day) == SALES_DAYS
    assert max(per_day) == today.isoformat()
    assert len(set(per_day.values())) > 1  # 날짜마다 다름

    # DB 에는 시간대별 CSV 가 하루 합계로 들어간다
    assert sum(per_day.values()) == sum(qty for _, _, qty in build_sales(today))

    # 음료는 평일↑(오피스 상권), 홀케이크·디저트는 주말↑
    rows = build_sales(FIXED_TODAY)
    assert _per_weekday_avg(rows, "에스프레소 음료", weekend=False) > _per_weekday_avg(rows, "에스프레소 음료", weekend=True)
    assert _per_weekday_avg(rows, "홀케이크", weekend=True) > _per_weekday_avg(rows, "홀케이크", weekend=False)
    assert _per_weekday_avg(rows, "마카롱", weekend=True) > _per_weekday_avg(rows, "마카롱", weekend=False)

    uploads = client.get("/api/v1/sales/uploads", headers=headers).json()
    assert len(uploads) == 1 and uploads[0]["saved"] is True


def test_hourly_sales_show_time_patterns():
    """빵은 아침, 샌드위치는 점심, 디저트는 오후, 홀케이크는 저녁에 가장 많이 팔린다."""
    rows = build_hourly_sales(FIXED_TODAY)
    assert rows == build_hourly_sales(FIXED_TODAY)  # 시드 고정: 같은 날짜면 같은 데이터

    per_hour: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for _, hour, name, qty in rows:
        per_hour[name][hour] += qty
    peak = {name: max(hours, key=hours.get) for name, hours in per_hour.items()}
    assert 8 <= peak["브레드"] <= 10
    assert 11 <= peak["샌드위치"] <= 13
    assert 14 <= peak["마카롱"] <= 16 and 14 <= peak["양과자"] <= 16
    assert 17 <= peak["홀케이크"] <= 19
    assert all(8 <= hour <= 21 for hours in per_hour.values() for hour in hours)  # 영업시간 안


def test_cli_export_sales_writes_hourly_csv(tmp_path, capsys):
    path = tmp_path / "hourly.csv"
    assert main(["--export-sales", str(path)]) == 0  # 계정 없이 동작, DB 안 씀
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "판매일자,판매시간,메뉴명,판매수량"
    assert len(lines) - 1 == len(build_hourly_sales(today_kst()))


def test_seed_stock_orders_and_dashboard(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    headers = login(client)

    inventory = client.get("/api/v1/inventory/", headers=headers).json()
    low = [row for row in inventory if row["is_low_stock"]]
    assert 0 < len(low) < len(inventory)
    targets = {p["name"]: p["target"] for p in PRODUCTS}
    assert all(row["quantity"] == targets[row["product_name"]] for row in inventory)

    # 서비스 함수를 거쳤으므로 재고 이력이 남는다
    log_types = {log["change_type"] for log in client.get("/api/v1/inventory/logs?limit=500", headers=headers).json()}
    assert {"RECEIVE", "SALE", "ADJUST"} <= log_types

    drafts = client.get("/api/v1/order-drafts/", headers=headers).json()
    assert sorted(d["status"] for d in drafts) == ["APPROVED", "PENDING"]
    pending = next(d for d in drafts if d["status"] == "PENDING")
    assert {i["product_name"] for i in pending["items"]} == {row["product_name"] for row in low}
    assert all(i["explanation"]["factors"] for i in pending["items"])
    orders = client.get("/api/v1/orders/", headers=headers).json()
    assert len(orders) == 1 and orders[0]["status"] == "ORDERED" and orders[0]["total_amount"]

    summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert summary["pending_drafts_count"] == 1
    assert summary["today_draft"]["status"] == "PENDING"
    assert len(summary["shortages"]) == len(low)
    assert summary["pending_orders_count"] == 1

    # 입고 확인 시연: ORDERED → DELIVERED 가 실제로 된다
    res = client.post(f"/api/v1/orders/{orders[0]['id']}/receive", headers=headers)
    assert res.status_code == 200, res.text


def test_seed_twice_creates_nothing_new(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    before = table_counts(db)

    report = seed_demo(db, EMAIL, PASSWORD)

    assert table_counts(db) == before
    assert sum(report.created.values()) == 0
    assert report.skipped["메뉴"] == len(MENUS)


def test_seed_rejects_wrong_password_for_existing_account(client, db):
    seed_demo(db, EMAIL, PASSWORD)
    with pytest.raises(SeedError):
        seed_demo(db, EMAIL, "other-password-999")


def test_seed_refuses_account_with_another_store(client, db):
    owner_with_store(client, email=EMAIL)  # 다른 이름의 매장이 이미 있는 계정
    with pytest.raises(SeedError):
        seed_demo(db, EMAIL, DEFAULT_PASSWORD)
    assert db.query(Supplier).count() == 0


def test_seed_leaves_legacy_demo_account_untouched(client, db):
    """예전 데모 구성(커피 8종) 계정에는 새 구성을 섞지 않는다 → 새 이메일로 실행해야 함."""
    headers = auth_headers(client, email=EMAIL)
    client.post("/api/v1/stores/", json={"name": LEGACY_STORE_NAMES[0], "business_type": "cafe"}, headers=headers)
    with pytest.raises(SeedError, match="새 이메일"):
        seed_demo(db, EMAIL, DEFAULT_PASSWORD)
    assert db.query(Supplier).count() == 0 and db.query(Menu).count() == 0


def test_cli_requires_credentials(monkeypatch):
    monkeypatch.delenv("DEMO_EMAIL", raising=False)
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(SystemExit):
        main([])
