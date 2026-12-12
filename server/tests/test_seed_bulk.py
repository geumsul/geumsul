"""샘플 사장님 30명 시드 스크립트 (#195)."""
import pytest

from app.models.alert import Alert
from app.models.menu_alias import MenuAlias
from app.models.order_draft_item_log import OrderDraftItemLog
from app.models.store import Store
from app.models.store_event import StoreEvent
from scripts.seed_bulk import (
    SAMPLE_COUNT,
    build_account,
    main,
    seed_bulk,
    simulate_counts,
    table_counts,
)
from scripts.seed_demo import STORE_NAME, seed_demo
from tests.conftest import TestingSession
from tests.utils import owner_with_store

PASSWORD = "sample-pass-1234"
DEMO_EMAIL = "demo@orderfit.com"


@pytest.fixture()
def db(client):
    """client fixture 가 만든 테이블을 그대로 쓰는 세션."""
    session = TestingSession()
    yield session
    session.close()


def test_accounts_are_varied():
    accounts = [build_account(index) for index in range(SAMPLE_COUNT)]
    assert [a["email"] for a in accounts] == [f"sample{n:02d}@example.com" for n in range(1, 31)]
    assert len({a["store_name"] for a in accounts}) == SAMPLE_COUNT
    assert len({a["address"].split()[0] for a in accounts}) >= 10  # 시·도가 다양하게
    # 거래처·메뉴 이름 조합이 계정마다 다르다
    assert len({tuple(s["name"] for s in a["suppliers"]) for a in accounts}) == SAMPLE_COUNT
    assert len({tuple(m["name"] for m in a["menus"]) for a in accounts}) == SAMPLE_COUNT
    for account in accounts:
        supplier_names = {s["name"] for s in account["suppliers"]}
        product_names = {p["name"] for p in account["product_specs"]}
        assert {p["supplier"] for p in account["product_specs"]} <= supplier_names
        assert all(set(m["recipe"]) <= product_names for m in account["menus"])
        assert len({m["name"] for m in account["menus"]}) == len(account["menus"])


def test_seed_bulk_adds_extra_steps(client, db):
    reports, failures = seed_bulk(db, PASSWORD, count=3)
    assert failures == [] and len(reports) == 3

    stores = db.query(Store).all()
    assert {s.name for s in stores} == {build_account(i)["store_name"] for i in range(3)}
    for store in stores:
        assert 1 <= db.query(StoreEvent).filter(StoreEvent.store_id == store.id).count() <= 2
        assert 1 <= db.query(MenuAlias).filter(MenuAlias.store_id == store.id).count() <= 2
        assert db.query(OrderDraftItemLog).filter(OrderDraftItemLog.store_id == store.id).count() == 1
        assert 1 <= db.query(Alert).filter(Alert.store_id == store.id).count() <= 2

    counts = table_counts(db)
    assert counts["model_versions"] == 0 and counts["forecasts"] == 0


def test_seed_bulk_logs_in_and_shows_edited_draft(client, db):
    seed_bulk(db, PASSWORD, count=1)
    res = client.post("/api/v1/auth/login", data={"username": "sample01@example.com", "password": PASSWORD})
    assert res.status_code == 200, res.text
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}

    drafts = client.get("/api/v1/order-drafts/", headers=headers).json()
    pending = next(d for d in drafts if d["status"] == "PENDING")
    assert any(item["adjusted_quantity"] is not None for item in pending["items"])
    assert client.get("/api/v1/stores/me", headers=headers).json()["name"] == build_account(0)["store_name"]


def test_seed_bulk_twice_creates_nothing_new(client, db):
    seed_bulk(db, PASSWORD, count=2)
    before = table_counts(db)

    reports, failures = seed_bulk(db, PASSWORD, count=2)

    assert failures == []
    assert table_counts(db) == before
    assert all(sum(report.created.values()) == 0 for report in reports.values())


def test_seed_bulk_leaves_demo_account_untouched(client, db):
    seed_demo(db, DEMO_EMAIL, "demo-pass-1234")
    demo_store = db.query(Store).filter(Store.name == STORE_NAME).one()
    before = {
        model.__tablename__: db.query(model).filter(model.store_id == demo_store.id).count()
        for model in (StoreEvent, MenuAlias, OrderDraftItemLog, Alert)
    }

    seed_bulk(db, PASSWORD, count=2)

    after = {
        model.__tablename__: db.query(model).filter(model.store_id == demo_store.id).count()
        for model in (StoreEvent, MenuAlias, OrderDraftItemLog, Alert)
    }
    assert after == before == {"store_events": 0, "menu_aliases": 0, "order_draft_item_logs": 0, "alerts": 0}


def test_seed_bulk_skips_failed_account_and_continues(client, db):
    owner_with_store(client, email="sample01@example.com")  # 다른 비밀번호·다른 매장이 이미 있는 계정
    reports, failures = seed_bulk(db, PASSWORD, count=2)

    assert [email for email, _ in failures] == ["sample01@example.com"]
    assert list(reports) == ["sample02@example.com"]


def test_full_run_fills_every_table_to_30():
    """30개 계정이면 AI 쪽 테이블(model_versions·forecasts)을 빼고 모든 테이블이 30건 이상."""
    counts = simulate_counts()
    assert counts["model_versions"] == 0 and counts["forecasts"] == 0
    short = {name: n for name, n in counts.items() if n < 30 and name not in ("model_versions", "forecasts")}
    assert short == {}
    assert counts["users"] == counts["stores"] == SAMPLE_COUNT


def test_cli_dry_run_prints_table(capsys):
    assert main(["--dry-run", "--count", "2"]) == 0
    out = capsys.readouterr().out
    assert "| 테이블 | 예상 건수 |" in out
    assert "| stores | 2 |" in out
    assert "| order_draft_item_logs | 2 |" in out


def test_cli_requires_password(monkeypatch):
    monkeypatch.delenv("SAMPLE_PASSWORD", raising=False)
    with pytest.raises(SystemExit):
        main([])
