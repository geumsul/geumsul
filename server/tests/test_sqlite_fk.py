"""테스트 DB(SQLite)에서도 FK 검사가 켜져 있는지 확인 (#41)."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models.inventory import Inventory
from tests.conftest import TestingSession
from tests.utils import owner_with_store


def test_foreign_keys_pragma_is_on(client):
    db = TestingSession()
    try:
        assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1
    finally:
        db.close()


def test_fk_violation_is_raised(client):
    """없는 품목을 가리키는 재고 행은 저장되지 않는다 (예전엔 SQLite 가 그냥 저장했음)."""
    headers = owner_with_store(client)
    store_id = client.get("/api/v1/stores/me", headers=headers).json()["id"]

    db = TestingSession()
    try:
        db.add(Inventory(store_id=store_id, product_id=99999, quantity=1))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()