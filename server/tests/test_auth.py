USER = {"email": "owner@geumsul.com", "password": "password123", "name": "김사장"}


def signup(client, **override):
    return client.post("/api/v1/auth/signup", json={**USER, **override})


def login(client, email=USER["email"], password=USER["password"]):
    return client.post("/api/v1/auth/login", data={"username": email, "password": password})


def test_health(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_signup_success(client):
    res = signup(client)
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == USER["email"]
    assert body["role"] == "owner"
    assert "password" not in body and "hashed_password" not in body


def test_signup_duplicate_email(client):
    signup(client)
    assert signup(client).status_code == 409


def test_signup_short_password(client):
    assert signup(client, password="short").status_code == 422


def test_login_and_me(client):
    signup(client)
    res = login(client)
    assert res.status_code == 200
    token = res.json()["access_token"]

    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == USER["email"]


def test_login_wrong_password(client):
    signup(client)
    assert login(client, password="wrong-password").status_code == 401


def test_me_without_token(client):
    assert client.get("/api/v1/users/me").status_code == 401


def test_me_with_bad_token(client):
    res = client.get("/api/v1/users/me", headers={"Authorization": "Bearer not-a-token"})
    assert res.status_code == 401
