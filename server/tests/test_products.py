from tests.utils import auth_headers, owner_with_store

PRODUCT = {"name": "양파", "unit": "kg", "safety_stock": 5, "lead_time": 2, "expiration_date": 14}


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