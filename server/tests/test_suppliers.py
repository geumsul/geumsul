from tests.utils import auth_headers, owner_with_store

SUPPLIER = {
    "name": "성남청과",
    "contact_info": "010-1234-5678",
    "order_deadline": "14:00",
    "min_order_quantity": 5,
}


def test_create_supplier_uses_my_store(client):
    headers = owner_with_store(client)
    my_store = client.get("/api/v1/stores/me", headers=headers).json()

    res = client.post("/api/v1/suppliers/", json=SUPPLIER, headers=headers)
    assert res.status_code == 201
    body = res.json()
    assert body["store_id"] == my_store["id"]
    assert body["order_deadline"] == "14:00"
    assert body["min_order_quantity"] == 5


def test_create_supplier_without_store(client):
    headers = auth_headers(client)  # 매장 미등록
    assert client.post("/api/v1/suppliers/", json=SUPPLIER, headers=headers).status_code == 404


def test_invalid_deadline_rejected(client):
    headers = owner_with_store(client)
    for bad in ["25:00", "2pm", "14-00", "9:00"]:
        res = client.post("/api/v1/suppliers/", json={**SUPPLIER, "order_deadline": bad}, headers=headers)
        assert res.status_code == 422, bad


def test_min_order_quantity_must_be_positive(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/suppliers/", json={**SUPPLIER, "min_order_quantity": 0}, headers=headers)
    assert res.status_code == 422


def test_list_only_my_suppliers(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    client.post("/api/v1/suppliers/", json=SUPPLIER, headers=a)
    client.post("/api/v1/suppliers/", json={**SUPPLIER, "name": "분당수산"}, headers=b)

    names = [s["name"] for s in client.get("/api/v1/suppliers/", headers=a).json()]
    assert names == ["성남청과"]


def test_cannot_touch_other_store_supplier(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    supplier_id = client.post("/api/v1/suppliers/", json=SUPPLIER, headers=a).json()["id"]

    assert client.get(f"/api/v1/suppliers/{supplier_id}", headers=b).status_code == 404
    assert client.put(f"/api/v1/suppliers/{supplier_id}", json={"name": "해킹"}, headers=b).status_code == 404
    assert client.delete(f"/api/v1/suppliers/{supplier_id}", headers=b).status_code == 404

    assert client.get(f"/api/v1/suppliers/{supplier_id}", headers=a).json()["name"] == "성남청과"


def test_update_supplier(client):
    headers = owner_with_store(client)
    supplier_id = client.post("/api/v1/suppliers/", json=SUPPLIER, headers=headers).json()["id"]

    res = client.put(f"/api/v1/suppliers/{supplier_id}", json={"order_deadline": "16:30"}, headers=headers)
    assert res.status_code == 200
    assert res.json()["order_deadline"] == "16:30"
    assert res.json()["name"] == "성남청과"  # 보내지 않은 필드는 그대로


def test_delete_supplier_unlinks_products(client):
    headers = owner_with_store(client)
    supplier_id = client.post("/api/v1/suppliers/", json=SUPPLIER, headers=headers).json()["id"]
    product_id = client.post(
        "/api/v1/products/", json={"name": "양파", "supplier_id": supplier_id}, headers=headers
    ).json()["id"]

    assert client.delete(f"/api/v1/suppliers/{supplier_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/suppliers/{supplier_id}", headers=headers).status_code == 404

    # 품목은 남아 있고 거래처만 해제됨
    product = client.get(f"/api/v1/products/{product_id}", headers=headers).json()
    assert product["supplier_id"] is None


def test_suppliers_require_token(client):
    assert client.get("/api/v1/suppliers/").status_code == 401