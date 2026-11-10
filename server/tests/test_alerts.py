from tests.utils import auth_headers, owner_with_store


def make_alert(client, headers) -> int:
    res = client.post("/api/v1/alerts/dummy", headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_list_alerts(client):
    headers = owner_with_store(client)
    a1 = make_alert(client, headers)
    a2 = make_alert(client, headers)

    alerts = client.get("/api/v1/alerts/", headers=headers).json()
    assert [a["id"] for a in alerts] == [a2, a1]  # 최신순
    assert all(a["is_read"] is False for a in alerts)


def test_mark_read_with_patch(client):
    headers = owner_with_store(client)
    alert_id = make_alert(client, headers)

    res = client.patch(f"/api/v1/alerts/{alert_id}", headers=headers)  # body 없이 → 읽음
    assert res.status_code == 200 and res.json()["is_read"] is True

    res = client.patch(f"/api/v1/alerts/{alert_id}", json={"is_read": False}, headers=headers)
    assert res.json()["is_read"] is False


def test_unread_only_and_count(client):
    headers = owner_with_store(client)
    a1 = make_alert(client, headers)
    a2 = make_alert(client, headers)
    client.patch(f"/api/v1/alerts/{a1}", headers=headers)

    unread = client.get("/api/v1/alerts/?unread_only=true", headers=headers).json()
    assert [a["id"] for a in unread] == [a2]
    assert client.get("/api/v1/alerts/unread-count", headers=headers).json() == {"unread_count": 1}


def test_alert_type_filter_and_limit(client):
    headers = owner_with_store(client)
    for _ in range(3):
        make_alert(client, headers)

    assert len(client.get("/api/v1/alerts/?alert_type=LOW_STOCK", headers=headers).json()) == 3
    assert client.get("/api/v1/alerts/?alert_type=SALES_SPIKE", headers=headers).json() == []
    assert len(client.get("/api/v1/alerts/?limit=2", headers=headers).json()) == 2


def test_read_all(client):
    headers = owner_with_store(client)
    for _ in range(3):
        make_alert(client, headers)

    res = client.post("/api/v1/alerts/read-all", headers=headers)
    assert res.status_code == 200 and res.json()["updated"] == 3
    assert client.get("/api/v1/alerts/unread-count", headers=headers).json()["unread_count"] == 0
    assert client.post("/api/v1/alerts/read-all", headers=headers).json()["updated"] == 0


def test_alerts_only_my_store(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    alert_id = make_alert(client, a)

    assert client.get("/api/v1/alerts/", headers=b).json() == []
    assert client.patch(f"/api/v1/alerts/{alert_id}", headers=b).status_code == 404
    assert client.post("/api/v1/alerts/read-all", headers=b).json()["updated"] == 0
    assert client.get("/api/v1/alerts/", headers=a).json()[0]["is_read"] is False


def test_old_read_path_removed(client):
    headers = owner_with_store(client)
    alert_id = make_alert(client, headers)
    assert client.patch(f"/api/v1/alerts/{alert_id}/read", headers=headers).status_code in (404, 405)


def test_alerts_require_token(client):
    assert client.get("/api/v1/alerts/").status_code == 401
    assert client.patch("/api/v1/alerts/1").status_code == 401


def test_alerts_without_store(client):
    headers = auth_headers(client)
    assert client.get("/api/v1/alerts/", headers=headers).status_code == 404