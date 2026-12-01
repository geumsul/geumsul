from tests.utils import auth_headers, owner_with_store

PRODUCT = {"name": "양파", "unit": "g", "safety_stock": 5, "lead_time": 2, "expiration_date": 14}
SUPPLIER = {"name": "성남청과", "order_deadline": "14:00", "min_order_quantity": 1}


def create_supplier(client, headers, name="성남청과") -> int:
    res = client.post("/api/v1/suppliers/", json={**SUPPLIER, "name": name}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_create_product_uses_my_store(client):
    headers = owner_with_store(client)
    my_store = client.get("/api/v1/stores/me", headers=headers).json()

    res = client.post("/api/v1/products/", json=PRODUCT, headers=headers)
    assert res.status_code == 201
    body = res.json()
    assert body["store_id"] == my_store["id"]
    assert body["unit"] == "g" and body["safety_stock"] == 5


def test_create_product_without_store(client):
    headers = auth_headers(client)  # 매장 미등록
    assert client.post("/api/v1/products/", json=PRODUCT, headers=headers).status_code == 404


def test_negative_safety_stock_rejected(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/products/", json={**PRODUCT, "safety_stock": -1}, headers=headers)
    assert res.status_code == 422


def test_list_only_my_products(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    client.post("/api/v1/products/", json=PRODUCT, headers=a)
    client.post("/api/v1/products/", json={**PRODUCT, "name": "대파"}, headers=b)

    names = [p["name"] for p in client.get("/api/v1/products/", headers=a).json()]
    assert names == ["양파"]


def test_cannot_touch_other_store_product(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    product_id = client.post("/api/v1/products/", json=PRODUCT, headers=a).json()["id"]

    assert client.get(f"/api/v1/products/{product_id}", headers=b).status_code == 404
    assert client.put(f"/api/v1/products/{product_id}", json={"name": "해킹"}, headers=b).status_code == 404
    assert client.delete(f"/api/v1/products/{product_id}", headers=b).status_code == 404

    # A 의 품목은 그대로
    assert client.get(f"/api/v1/products/{product_id}", headers=a).json()["name"] == "양파"


def test_update_and_delete_product(client):
    headers = owner_with_store(client)
    product_id = client.post("/api/v1/products/", json=PRODUCT, headers=headers).json()["id"]

    res = client.put(f"/api/v1/products/{product_id}", json={"safety_stock": 10}, headers=headers)
    assert res.status_code == 200 and res.json()["safety_stock"] == 10

    assert client.delete(f"/api/v1/products/{product_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/products/{product_id}", headers=headers).status_code == 404


def test_products_require_token(client):
    assert client.get("/api/v1/products/").status_code == 401


# ---------- 2-2: 거래처 연결 검증 ----------

def test_create_product_with_my_supplier(client):
    headers = owner_with_store(client)
    supplier_id = create_supplier(client, headers)

    res = client.post("/api/v1/products/", json={**PRODUCT, "supplier_id": supplier_id}, headers=headers)
    assert res.status_code == 201
    assert res.json()["supplier_id"] == supplier_id


def test_create_product_with_nonexistent_supplier(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/products/", json={**PRODUCT, "supplier_id": 9999}, headers=headers)
    assert res.status_code == 400


def test_create_product_with_other_store_supplier(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    b_supplier_id = create_supplier(client, b, name="B매장 거래처")

    res = client.post("/api/v1/products/", json={**PRODUCT, "supplier_id": b_supplier_id}, headers=a)
    assert res.status_code == 400


def test_update_product_supplier_validation(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    my_supplier_id = create_supplier(client, a)
    b_supplier_id = create_supplier(client, b, name="B매장 거래처")
    product_id = client.post("/api/v1/products/", json=PRODUCT, headers=a).json()["id"]

    # 남의 매장 거래처로 변경 → 400, 기존 값 유지
    res = client.put(f"/api/v1/products/{product_id}", json={"supplier_id": b_supplier_id}, headers=a)
    assert res.status_code == 400
    assert client.get(f"/api/v1/products/{product_id}", headers=a).json()["supplier_id"] is None

    # 내 거래처로 변경 → 200
    res = client.put(f"/api/v1/products/{product_id}", json={"supplier_id": my_supplier_id}, headers=a)
    assert res.status_code == 200 and res.json()["supplier_id"] == my_supplier_id


def test_update_product_unlink_supplier(client):
    headers = owner_with_store(client)
    supplier_id = create_supplier(client, headers)
    product_id = client.post(
        "/api/v1/products/", json={**PRODUCT, "supplier_id": supplier_id}, headers=headers
    ).json()["id"]

    # null 을 보내면 거래처 해제
    res = client.put(f"/api/v1/products/{product_id}", json={"supplier_id": None}, headers=headers)
    assert res.status_code == 200
    assert res.json()["supplier_id"] is None


# ---------- #30: 단위 · 카테고리 · 단가 · 묶음 단위 ----------

BEAN = {
    "name": "원두",
    "unit": "g",
    "category": "bean",
    "unit_price": 25000,
    "pack_size": 1000,
    "safety_stock": 500,
}


def test_create_product_with_cafe_fields(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/products/", json=BEAN, headers=headers)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["unit"] == "g"
    assert body["category"] == "bean"
    assert body["unit_price"] == 25000
    assert body["pack_size"] == 1000


def test_new_fields_are_optional(client):
    headers = owner_with_store(client)
    body = client.post("/api/v1/products/", json={"name": "기타 재료"}, headers=headers).json()
    assert body["unit"] is None and body["category"] is None
    assert body["unit_price"] is None and body["pack_size"] is None


def test_decimal_pack_size(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/products/", json={**BEAN, "name": "우유", "unit": "ml", "category": "dairy", "pack_size": "930.5"}, headers=headers)
    assert res.status_code == 201
    assert res.json()["pack_size"] == 930.5


def test_cafe_fields_validation(client):
    headers = owner_with_store(client)
    bad = [
        {**BEAN, "unit": "kg"},          # 허용 안 된 단위
        {**BEAN, "unit": "개"},          # 한글 대신 "ea"
        {**BEAN, "category": "meat"},    # 허용 안 된 카테고리
        {**BEAN, "unit_price": -1},      # 음수 단가
        {**BEAN, "unit_price": 1.5},     # 단가는 정수(원)
        {**BEAN, "pack_size": 0},        # 묶음 단위 0
        {**BEAN, "pack_size": -10},      # 음수
        {**BEAN, "pack_size": "1.2345"}, # 소수 넷째 자리
    ]
    for body in bad:
        assert client.post("/api/v1/products/", json=body, headers=headers).status_code == 422, body


def test_update_cafe_fields(client):
    headers = owner_with_store(client)
    product_id = client.post("/api/v1/products/", json=BEAN, headers=headers).json()["id"]

    res = client.put(f"/api/v1/products/{product_id}", json={"unit_price": 27000, "pack_size": 500}, headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["unit_price"] == 27000 and body["pack_size"] == 500
    assert body["unit"] == "g" and body["category"] == "bean"  # 보내지 않은 필드는 그대로

    assert client.put(f"/api/v1/products/{product_id}", json={"unit": "kg"}, headers=headers).status_code == 422


def test_filter_by_category(client):
    headers = owner_with_store(client)
    client.post("/api/v1/products/", json=BEAN, headers=headers)
    client.post("/api/v1/products/", json={"name": "우유", "unit": "ml", "category": "dairy"}, headers=headers)
    client.post("/api/v1/products/", json={"name": "컵", "unit": "ea", "category": "supply"}, headers=headers)

    names = [p["name"] for p in client.get("/api/v1/products/?category=dairy", headers=headers).json()]
    assert names == ["우유"]
    assert len(client.get("/api/v1/products/", headers=headers).json()) == 3
    assert client.get("/api/v1/products/?category=meat", headers=headers).status_code == 422


def test_product_options(client):
    res = client.get("/api/v1/products/options")
    assert res.status_code == 200
    body = res.json()
    assert {"value": "ea", "label": "개"} in body["units"]
    assert [u["value"] for u in body["units"]] == ["g", "ml", "ea"]
    assert {"value": "bean", "label": "원두"} in body["categories"]


def test_unit_shown_in_inventory_and_menu(client):
    """재고·메뉴 응답에도 단위가 값("ea")으로 나온다."""
    headers = owner_with_store(client)
    cup = client.post("/api/v1/products/", json={"name": "컵", "unit": "ea"}, headers=headers).json()["id"]

    stock = client.get("/api/v1/inventory/", headers=headers).json()[0]
    assert stock["unit"] == "ea"

    menu = client.post("/api/v1/menus/", json={"name": "테이크아웃 컵", "recipe": [{"product_id": cup, "quantity": 1}]}, headers=headers).json()
    assert menu["recipe"][0]["unit"] == "ea"