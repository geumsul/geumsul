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


def default_supplier_id(client, headers: dict, name: str = "기본 거래처") -> int:
    """발주(초안 승인)하려면 품목에 거래처가 있어야 한다 (#65). 테스트용 기본 거래처를 찾거나 만든다."""
    for supplier in client.get("/api/v1/suppliers/", headers=headers).json():
        if supplier["name"] == name:
            return supplier["id"]
    res = client.post("/api/v1/suppliers/", json={"name": name}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def owner_with_store(client, email: str = "owner@geumsul.com") -> dict:
    """매장까지 등록된 사장님의 헤더."""
    headers = auth_headers(client, email=email)
    create_store(client, headers, name=f"{email} 매장")
    return headers