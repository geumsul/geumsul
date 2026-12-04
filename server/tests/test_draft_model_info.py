"""발주 초안 응답의 예측 모델 정보 (#119): model_name / model_version / algorithm."""
import pytest

from app.core.config import settings
from app.models.forecast import ModelVersion
from tests.conftest import TestingSession
from tests.test_draft_generate import add_forecasts, create_menu, create_product, generate, setup_bean, store_id_of
from tests.utils import owner_with_store

LGBM = "menu_demand_lgbm_global"
PROPHET = "menu_demand"
DAYS = {0: 10, 1: 20, 2: 30}


@pytest.fixture(autouse=True)
def draft_model(monkeypatch):
    monkeypatch.setattr(settings, "DRAFT_MODEL_NAME", LGBM)


def active_model(name: str, version: str, algorithm: str) -> int:
    with TestingSession() as db:
        mv = ModelVersion(name=name, version=version, algorithm=algorithm, is_active=True)
        db.add(mv)
        db.commit()
        return mv.id


def model_fields(body: dict) -> tuple:
    return body["model_name"], body["model_version"], body["algorithm"]


def test_designated_model_in_list_and_detail(client):
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    lgbm = active_model(LGBM, "2026.12.04", "lightgbm")
    prophet = active_model(PROPHET, "2026.12.04", "prophet")  # id 가 더 커도 지정 모델 사용 (#117)
    add_forecasts(store_id, americano, lgbm, DAYS)
    add_forecasts(store_id, americano, prophet, {0: 100, 1: 100, 2: 100})

    draft = generate(client, headers)["draft"]
    expected = (LGBM, "2026.12.04", "lightgbm")
    assert model_fields(draft) == expected
    assert draft["items"][0]["explanation"]["model"] == {"name": LGBM, "version": "2026.12.04", "algorithm": "lightgbm"}

    detail = client.get(f"/api/v1/order-drafts/{draft['id']}", headers=headers).json()
    assert model_fields(detail) == expected
    [listed] = client.get("/api/v1/order-drafts/", headers=headers).json()
    assert model_fields(listed) == expected


def test_fallback_model_is_reported(client):
    """지정 모델 예측이 없어 대체 모델을 쓰면 실제로 쓴 모델(Prophet)이 나온다."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    add_forecasts(store_id, americano, active_model(PROPHET, "2026.12.01", "prophet"), DAYS)

    draft = generate(client, headers)["draft"]
    assert model_fields(draft) == (PROPHET, "2026.12.01", "prophet")


def test_mixed_models_are_null(client):
    """대체 상황에서 메뉴마다 다른 모델이 쓰이면 초안 단위 모델은 null, 품목별로는 남는다."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=0)
    milk = create_product(client, headers, "우유", "ml", pack_size=1000, safety_stock=0, lead_time=1, order_cycle_days=2)
    latte = create_menu(client, headers, "라떼", [{"product_id": milk, "quantity": 200}])
    add_forecasts(store_id, americano, active_model("demand_a", "v1", "prophet"), DAYS)
    add_forecasts(store_id, latte, active_model("demand_b", "v1", "xgboost"), DAYS)

    draft = generate(client, headers)["draft"]
    assert model_fields(draft) == (None, None, None)
    item_models = {i["product_name"]: i["explanation"]["model"]["name"] for i in draft["items"]}
    assert item_models == {"원두": "demand_a", "우유": "demand_b"}


def test_safety_stock_only_item_does_not_hide_model(client):
    """예측 없이 안전재고 때문에만 들어간 품목(모델 null)이 있어도 초안 모델은 그대로."""
    headers = owner_with_store(client)
    store_id = store_id_of(client, headers)
    _, americano = setup_bean(client, headers, stock=500)
    create_product(client, headers, "컵", "ea", safety_stock=100, lead_time=1, order_cycle_days=1)  # 재고 0 < 안전재고
    add_forecasts(store_id, americano, active_model(LGBM, "2026.12.04", "lightgbm"), DAYS)

    draft = generate(client, headers)["draft"]
    by_name = {i["product_name"]: i["explanation"]["model"] for i in draft["items"]}
    assert by_name["컵"] is None
    assert model_fields(draft) == (LGBM, "2026.12.04", "lightgbm")


def test_dummy_draft_has_no_model(client):
    """더미 초안은 예측을 안 쓰므로 모델 정보 없음."""
    headers = owner_with_store(client)
    create_product(client, headers, "양파", "g")
    draft_id = client.post("/api/v1/order-drafts/dummy", headers=headers).json()["draft_id"]
    detail = client.get(f"/api/v1/order-drafts/{draft_id}", headers=headers).json()
    assert model_fields(detail) == (None, None, None)
