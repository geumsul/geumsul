"""model_versions / forecasts 테이블 제약 테스트 (API 없이 ORM 으로 직접 확인)."""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  ← 모든 테이블을 metadata 에 등록
from app.db.base import Base
from app.models import Forecast, Menu, ModelVersion, Store, User


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        yield session
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def menu(db) -> Menu:
    user = User(email="owner@geumsul.com", hashed_password="x", name="김사장")
    db.add(user)
    db.flush()
    store = Store(owner_id=user.id, name="금술 카페", business_type="cafe")
    db.add(store)
    db.flush()
    menu = Menu(store_id=store.id, name="아이스 아메리카노", price=4500)
    db.add(menu)
    db.commit()
    return menu


def make_version(db, name="menu_demand", version="2026.12.01", is_active=False, **kw) -> ModelVersion:
    mv = ModelVersion(name=name, version=version, algorithm="prophet", is_active=is_active, **kw)
    db.add(mv)
    db.commit()
    return mv


def make_forecast(db, menu, mv, target_date=date(2026, 12, 2), **kw) -> Forecast:
    values = dict(predicted_qty=Decimal("41.2"), lower_qty=Decimal("30.5"), upper_qty=Decimal("52.0"))
    values.update(kw)
    fc = Forecast(store_id=menu.store_id, menu_id=menu.id, model_version_id=mv.id, target_date=target_date, **values)
    db.add(fc)
    db.commit()
    return fc


# ---------- model_versions ----------

def test_model_version_defaults_and_metrics(db):
    mv = make_version(db, metrics={"mape": 0.18, "rmse": 4.2}, trained_at=datetime(2026, 12, 1, tzinfo=timezone.utc))
    db.refresh(mv)
    assert mv.is_active is False
    assert mv.metrics == {"mape": 0.18, "rmse": 4.2}
    assert mv.created_at is not None


def test_model_version_name_version_unique(db):
    make_version(db, version="v1")
    with pytest.raises(IntegrityError):
        make_version(db, version="v1")


def test_only_one_active_version_per_name(db):
    make_version(db, version="v1", is_active=True)
    with pytest.raises(IntegrityError):
        make_version(db, version="v2", is_active=True)


def test_inactive_versions_and_other_names_allowed(db):
    make_version(db, version="v1", is_active=True)
    make_version(db, version="v2", is_active=False)
    make_version(db, version="v3", is_active=False)
    # 모델 종류가 다르면 각각 활성 버전 1개씩 가능
    make_version(db, name="anomaly", version="v1", is_active=True)
    assert db.query(ModelVersion).filter_by(is_active=True).count() == 2


# ---------- forecasts ----------

def test_forecast_saved_with_numeric_and_defaults(db, menu):
    mv = make_version(db)
    fc = make_forecast(db, menu, mv, predicted_qty=Decimal("41.235"))
    db.refresh(fc)
    assert fc.predicted_qty == Decimal("41.235")
    assert fc.lower_qty == Decimal("30.5")
    assert fc.is_cold_start is False
    assert fc.generated_at is not None
    assert fc.model_version.algorithm == "prophet"


def test_forecast_cold_start_without_interval(db, menu):
    mv = make_version(db)
    fc = make_forecast(db, menu, mv, lower_qty=None, upper_qty=None, is_cold_start=True)
    db.refresh(fc)
    assert fc.is_cold_start is True
    assert fc.lower_qty is None and fc.upper_qty is None


def test_forecast_same_menu_date_version_unique(db, menu):
    mv = make_version(db)
    make_forecast(db, menu, mv)
    with pytest.raises(IntegrityError):
        make_forecast(db, menu, mv)


def test_forecast_other_date_or_version_allowed(db, menu):
    v1 = make_version(db, version="v1")
    v2 = make_version(db, version="v2")
    make_forecast(db, menu, v1, target_date=date(2026, 12, 2))
    make_forecast(db, menu, v1, target_date=date(2026, 12, 3))
    make_forecast(db, menu, v2, target_date=date(2026, 12, 2))
    assert db.query(Forecast).count() == 3
