"""데모 매장 최근 판매 채우기 (#151): 빈 날짜만, 중복 없음, 재고는 그대로."""
from datetime import date, timedelta

import pytest
from sqlalchemy import func

from app.models.inventory import Inventory
from app.models.menu import Menu
from app.models.sale import Sale
from app.models.sales_upload import SalesUpload
from scripts.fill_demo_sales import daily_quantity, fill_demo_sales, find_demo_store_id, main
from scripts.seed_demo import MENUS, SeedError, seed_demo, weekday_factor
from tests.conftest import TestingSession
from tests.utils import owner_with_store

EMAIL = "demo@orderfit.com"
PASSWORD = "demo-pass-1234"
TODAY = date(2026, 12, 9)  # 수요일
LOGIN = ["--email", EMAIL, "--password", PASSWORD]


@pytest.fixture()
def db(client):
    """client fixture 가 테이블을 만들고 지운다. 같은 메모리 DB 세션."""
    session = TestingSession()
    yield session
    session.close()


def seeded_store_id(db, today=TODAY) -> int:
    seed_demo(db, EMAIL, PASSWORD, today=today)
    return find_demo_store_id(db, EMAIL, PASSWORD)


def sale_dates(db, store_id) -> set[date]:
    return {d for (d,) in db.query(Sale.sale_date).filter(Sale.store_id == store_id).distinct()}


def stock_snapshot(db, store_id) -> dict[int, float]:
    return {pid: float(qty) for pid, qty in db.query(Inventory.product_id, Inventory.quantity).filter(Inventory.store_id == store_id)}


# ---------- 채우기 ----------

def test_fills_only_empty_dates_until_yesterday(db):
    store_id = seeded_store_id(db)  # 시드: TODAY-13 ~ TODAY (14일)
    before = sale_dates(db, store_id)

    result = fill_demo_sales(db, store_id, TODAY)

    start, end = TODAY - timedelta(days=28), TODAY - timedelta(days=1)
    assert (result["start"], result["end"]) == (start, end)
    expected_new = {start + timedelta(days=k) for k in range(28)} - before
    assert set(result["added_dates"]) == expected_new and len(expected_new) == 15  # TODAY-28 ~ TODAY-14
    assert set(result["skipped_dates"]) == {d for d in before if start <= d <= end}  # 시드한 날 13일 (오늘 제외)
    assert result["rows"] == 15 * len(MENUS)
    assert sale_dates(db, store_id) == before | expected_new  # 기간 안이 빈 날 없이 채워짐
    assert result["unknown_menus"] == []


def test_rerun_adds_nothing(db):
    store_id = seeded_store_id(db)
    fill_demo_sales(db, store_id, TODAY)
    count = db.query(Sale).filter(Sale.store_id == store_id).count()

    again = fill_demo_sales(db, store_id, TODAY)

    assert again["added_dates"] == [] and again["rows"] == 0
    assert db.query(Sale).filter(Sale.store_id == store_id).count() == count


def test_next_day_fills_only_new_gap(db):
    """다음 날 다시 실행하면 새로 비게 된 어제 하루만 채운다 (어제는 시드한 날이면 건너뜀)."""
    store_id = seeded_store_id(db, today=TODAY - timedelta(days=5))  # 시드: TODAY-18 ~ TODAY-5
    fill_demo_sales(db, store_id, TODAY - timedelta(days=1))

    result = fill_demo_sales(db, store_id, TODAY)

    assert result["added_dates"] == [TODAY - timedelta(days=1)]


def test_include_today(db):
    store_id = seeded_store_id(db, today=TODAY - timedelta(days=40))  # 기간과 겹치지 않음

    result = fill_demo_sales(db, store_id, TODAY, days=7, include_today=True)

    assert result["end"] == TODAY
    assert result["added_dates"] == [TODAY - timedelta(days=6 - k) for k in range(7)]


def test_quantity_and_revenue_follow_seed_rules(db):
    store_id = seeded_store_id(db, today=TODAY - timedelta(days=40))
    fill_demo_sales(db, store_id, TODAY, days=7)
    menus = {m.id: m for m in db.query(Menu).filter(Menu.store_id == store_id)}
    spec_by_name = {spec["name"]: spec for spec in MENUS}

    for sale in db.query(Sale).filter(Sale.store_id == store_id, Sale.sale_date >= TODAY - timedelta(days=7)):
        menu = menus[sale.menu_id]
        spec = spec_by_name[menu.name]
        base = spec["daily"] * weekday_factor(spec, sale.sale_date.weekday())
        assert round(base * 0.85) <= sale.quantity <= round(base * 1.15)
        assert sale.quantity == daily_quantity(spec, sale.sale_date)  # (날짜, 메뉴)마다 고정
        assert sale.revenue == menu.price * int(sale.quantity)


def test_does_not_touch_stock_or_upload_history(db):
    store_id = seeded_store_id(db)
    stock = stock_snapshot(db, store_id)
    uploads = db.query(func.count(SalesUpload.id)).scalar()

    fill_demo_sales(db, store_id, TODAY)

    assert stock_snapshot(db, store_id) == stock
    assert db.query(func.count(SalesUpload.id)).scalar() == uploads


def test_skips_menus_not_in_seed(db, client):
    store_id = seeded_store_id(db, today=TODAY - timedelta(days=40))
    db.add(Menu(store_id=store_id, name="시즌 음료", price=6000, is_active=True))
    db.commit()

    result = fill_demo_sales(db, store_id, TODAY, days=3)

    assert result["unknown_menus"] == ["시즌 음료"]
    assert result["rows"] == 3 * len(MENUS)


# ---------- 데모 매장 확인 ----------

def test_wrong_password_rejected(db):
    seeded_store_id(db)
    with pytest.raises(SeedError):
        find_demo_store_id(db, EMAIL, "wrong-pass")


def test_other_store_rejected(db, client):
    owner_with_store(client, email="owner@geumsul.com")  # 매장 이름 "금술 1호점"
    with pytest.raises(SeedError):
        find_demo_store_id(db, "owner@geumsul.com", "password123")


# ---------- main ----------

def test_main_prints_summary(db, capsys, monkeypatch):
    seeded_store_id(db)
    monkeypatch.setattr("scripts.fill_demo_sales.today_kst", lambda: TODAY)

    assert main(LOGIN, session_factory=TestingSession) == 0
    out = capsys.readouterr().out
    assert "채운 날짜 15일" in out and "건너뛴 날짜 13일" in out
    assert PASSWORD not in out

    assert main(LOGIN, session_factory=TestingSession) == 0
    assert "채운 날짜 0일, 판매 0행" in capsys.readouterr().out


def test_main_wrong_password_returns_1(db, capsys):
    seeded_store_id(db)

    assert main(["--email", EMAIL, "--password", "wrong-pass"], session_factory=TestingSession) == 1
    assert "중단" in capsys.readouterr().err
