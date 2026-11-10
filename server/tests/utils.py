"""여러 테스트 파일에서 같이 쓰는 헬퍼."""

DEFAULT_PASSWORD = "password123"


def auth_headers(client, email: str = "owner@geumsul.com", name: str = "김사장") -> dict:
    """회원가입 + 로그인 후 Authorization 헤더를 돌려준다."""
    client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": DEFAULT_PASSWORD, "name": name},
    )
    res = client.post(
        "/api/v1/auth/login", data={"username": email, "password": DEFAULT_PASSWORD}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def create_store(client, headers: dict, name: str = "금술 1호점") -> dict:
    res = client.post(
        "/api/v1/stores/",
        json={"name": name, "business_type": "한식", "address": "성남시", "operating_days": "MON,TUE,WED"},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


def owner_with_store(client, email: str = "owner@geumsul.com") -> dict:
    """매장까지 등록된 사장님의 헤더."""
    headers = auth_headers(client, email=email)
    create_store(client, headers, name=f"{email} 매장")
    return headers