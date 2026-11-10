from tests.utils import auth_headers, owner_with_store

PRODUCT = {"name": "양파", "unit": "kg", "safety_stock": 5, "lead_time": 2, "expiration_date": 14}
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
    assert body["unit"] == "kg" and body["safety_stock"] == 5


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