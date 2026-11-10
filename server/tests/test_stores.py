from tests.utils import auth_headers, create_store


def test_create_store_links_to_owner(client):
    headers = auth_headers(client)
    store = create_store(client, headers)

    me = client.get("/api/v1/users/me", headers=headers).json()
    assert store["owner_id"] == me["id"]
    assert store["business_type"] == "한식"
    assert store["operating_days"] == "MON,TUE,WED"


def test_create_store_twice_conflict(client):
    headers = auth_headers(client)
    create_store(client, headers)
    res = client.post("/api/v1/stores/", json={"name": "2호점"}, headers=headers)
    assert res.status_code == 409


def test_owner_id_in_body_is_ignored(client):
    """body 에 owner_id 를 넣어도 남의 계정에 매장을 붙일 수 없다."""
    headers = auth_headers(client)
    res = client.post("/api/v1/stores/", json={"name": "꼼수", "owner_id": 999}, headers=headers)
    assert res.status_code == 201
    me = client.get("/api/v1/users/me", headers=headers).json()
    assert res.json()["owner_id"] == me["id"]


def test_get_my_store_without_store(client):
    headers = auth_headers(client)
    assert client.get("/api/v1/stores/me", headers=headers).status_code == 404


def test_get_and_update_my_store(client):
    headers = auth_headers(client)
    create_store(client, headers)

    res = client.put("/api/v1/stores/me", json={"address": "분당구 정자동"}, headers=headers)
    assert res.status_code == 200
    assert res.json()["address"] == "분당구 정자동"
    assert res.json()["name"] == "금술 1호점"  # 보내지 않은 필드는 그대로

    assert client.get("/api/v1/stores/me", headers=headers).json()["address"] == "분당구 정자동"


def test_store_api_requires_token(client):
    assert client.post("/api/v1/stores/", json={"name": "x"}).status_code == 401
    assert client.get("/api/v1/stores/me").status_code == 401