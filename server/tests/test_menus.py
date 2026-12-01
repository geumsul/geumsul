from tests.utils import auth_headers, owner_with_store

URL = "/api/v1/menus/"


def create_product(client, headers, name, unit="g") -> int:
    res = client.post("/api/v1/products/", json={"name": name, "unit": unit}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def americano(bean_id, cup_id, name="아메리카노"):
    return {
        "name": name,
        "price": 4500,
        "recipe": [
            {"product_id": bean_id, "quantity": 18},
            {"product_id": cup_id, "quantity": 1},
        ],
    }


def setup(client, email="owner@geumsul.com"):
    headers = owner_with_store(client, email=email)
    bean = create_product(client, headers, "원두", "g")
    cup = create_product(client, headers, "컵", "ea")
    return headers, bean, cup


# ---------- 등록 ----------

def test_create_menu_with_recipe(client):
    headers, bean, cup = setup(client)
    res = client.post(URL, json=americano(bean, cup), headers=headers)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["name"] == "아메리카노" and body["price"] == 4500 and body["is_active"] is True
    assert [(r["product_name"], r["unit"], r["quantity"]) for r in body["recipe"]] == [
        ("원두", "g", 18),
        ("컵", "ea", 1),
    ]


def test_create_menu_decimal_quantity(client):
    headers, bean, _ = setup(client)
    syrup = create_product(client, headers, "바닐라시럽", "ml")
    res = client.post(URL, json={"name": "바닐라라떼", "recipe": [{"product_id": syrup, "quantity": "7.5"}]}, headers=headers)
    assert res.status_code == 201
    assert res.json()["recipe"][0]["quantity"] == 7.5  # JSON 숫자로 응답


def test_create_menu_without_recipe(client):
    headers, _, _ = setup(client)
    res = client.post(URL, json={"name": "시즌 메뉴"}, headers=headers)
    assert res.status_code == 201
    assert res.json()["recipe"] == [] and res.json()["price"] is None


def test_recipe_validation(client):
    headers, bean, cup = setup(client)
    bad = [
        {"name": "x", "recipe": [{"product_id": bean, "quantity": 0}]},                 # 0
        {"name": "x", "recipe": [{"product_id": bean, "quantity": -1}]},                # 음수
        {"name": "x", "recipe": [{"product_id": bean, "quantity": "1.2345"}]},          # 소수 넷째 자리
        {"name": "x", "recipe": [{"product_id": bean, "quantity": 1}, {"product_id": bean, "quantity": 2}]},  # 중복
        {"name": "", "recipe": []},                                                     # 빈 이름
        {"name": "x", "price": -100},                                                   # 음수 가격
    ]
    for body in bad:
        assert client.post(URL, json=body, headers=headers).status_code == 422, body


def test_recipe_with_unknown_or_other_store_product(client):
    a, bean, _ = setup(client, "a@geumsul.com")
    b, b_bean, _ = setup(client, "b@geumsul.com")

    res = client.post(URL, json={"name": "x", "recipe": [{"product_id": 9999, "quantity": 1}]}, headers=a)
    assert res.status_code == 400
    res = client.post(URL, json={"name": "x", "recipe": [{"product_id": b_bean, "quantity": 1}]}, headers=a)
    assert res.status_code == 400
    assert client.get(URL, headers=a).json() == []


def test_duplicate_name(client):
    headers, bean, cup = setup(client)
    client.post(URL, json=americano(bean, cup), headers=headers)
    assert client.post(URL, json=americano(bean, cup), headers=headers).status_code == 409


def test_same_name_allowed_after_delete(client):
    headers, bean, cup = setup(client)
    menu_id = client.post(URL, json=americano(bean, cup), headers=headers).json()["id"]
    client.delete(f"{URL}{menu_id}", headers=headers)
    assert client.post(URL, json=americano(bean, cup), headers=headers).status_code == 201


def test_same_name_in_other_store_allowed(client):
    a, a_bean, a_cup = setup(client, "a@geumsul.com")
    b, b_bean, b_cup = setup(client, "b@geumsul.com")
    assert client.post(URL, json=americano(a_bean, a_cup), headers=a).status_code == 201
    assert client.post(URL, json=americano(b_bean, b_cup), headers=b).status_code == 201


# ---------- 조회 ----------

def test_list_and_include_inactive(client):
    headers, bean, cup = setup(client)
    m1 = client.post(URL, json=americano(bean, cup), headers=headers).json()["id"]
    m2 = client.post(URL, json=americano(bean, cup, name="카페라떼"), headers=headers).json()["id"]
    client.delete(f"{URL}{m1}", headers=headers)

    assert [m["id"] for m in client.get(URL, headers=headers).json()] == [m2]
    all_menus = client.get(f"{URL}?include_inactive=true", headers=headers).json()
    assert [(m["id"], m["is_active"]) for m in all_menus] == [(m1, False), (m2, True)]

    # 삭제한 메뉴도 상세 조회는 됨 (과거 판매 기록 확인용)
    assert client.get(f"{URL}{m1}", headers=headers).json()["is_active"] is False


def test_empty_list(client):
    headers, _, _ = setup(client)
    assert client.get(URL, headers=headers).json() == []


# ---------- 수정 ----------

def test_update_name_and_price_keeps_recipe(client):
    headers, bean, cup = setup(client)
    menu_id = client.post(URL, json=americano(bean, cup), headers=headers).json()["id"]

    res = client.put(f"{URL}{menu_id}", json={"name": "아이스 아메리카노", "price": 5000}, headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "아이스 아메리카노" and body["price"] == 5000
    assert len(body["recipe"]) == 2


def test_update_replaces_recipe(client):
    headers, bean, cup = setup(client)
    ice = create_product(client, headers, "얼음", "g")
    menu_id = client.post(URL, json=americano(bean, cup), headers=headers).json()["id"]

    new_recipe = [{"product_id": bean, "quantity": 20}, {"product_id": ice, "quantity": 150}]
    res = client.put(f"{URL}{menu_id}", json={"recipe": new_recipe}, headers=headers)
    assert res.status_code == 200
    assert [(r["product_name"], r["quantity"]) for r in res.json()["recipe"]] == [("원두", 20), ("얼음", 150)]

    # 빈 목록을 보내면 레시피 전부 삭제
    res = client.put(f"{URL}{menu_id}", json={"recipe": []}, headers=headers)
    assert res.json()["recipe"] == []


def test_update_duplicate_name(client):
    headers, bean, cup = setup(client)
    client.post(URL, json=americano(bean, cup), headers=headers)
    latte = client.post(URL, json=americano(bean, cup, name="카페라떼"), headers=headers).json()["id"]

    assert client.put(f"{URL}{latte}", json={"name": "아메리카노"}, headers=headers).status_code == 409
    assert client.put(f"{URL}{latte}", json={"name": "카페라떼"}, headers=headers).status_code == 200  # 자기 이름 그대로


def test_update_invalid_recipe_keeps_old(client):
    headers, bean, cup = setup(client)
    menu_id = client.post(URL, json=americano(bean, cup), headers=headers).json()["id"]

    res = client.put(f"{URL}{menu_id}", json={"recipe": [{"product_id": 9999, "quantity": 1}]}, headers=headers)
    assert res.status_code == 400
    assert len(client.get(f"{URL}{menu_id}", headers=headers).json()["recipe"]) == 2


def test_cannot_update_or_delete_deleted_menu(client):
    headers, bean, cup = setup(client)
    menu_id = client.post(URL, json=americano(bean, cup), headers=headers).json()["id"]
    assert client.delete(f"{URL}{menu_id}", headers=headers).status_code == 200

    assert client.put(f"{URL}{menu_id}", json={"price": 1}, headers=headers).status_code == 404
    assert client.delete(f"{URL}{menu_id}", headers=headers).status_code == 404


# ---------- 매장 격리 · 인증 ----------

def test_cannot_touch_other_store_menu(client):
    a, bean, cup = setup(client, "a@geumsul.com")
    b, _, _ = setup(client, "b@geumsul.com")
    menu_id = client.post(URL, json=americano(bean, cup), headers=a).json()["id"]

    assert client.get(URL, headers=b).json() == []
    assert client.get(f"{URL}{menu_id}", headers=b).status_code == 404
    assert client.put(f"{URL}{menu_id}", json={"price": 1}, headers=b).status_code == 404
    assert client.delete(f"{URL}{menu_id}", headers=b).status_code == 404
    assert client.get(f"{URL}{menu_id}", headers=a).json()["is_active"] is True


def test_menus_require_token(client):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json={"name": "x"}).status_code == 401


def test_menus_without_store(client):
    headers = auth_headers(client)
    assert client.get(URL, headers=headers).status_code == 404


# ---------- 품목 삭제 보호 ----------

def test_product_in_recipe_cannot_be_deleted(client):
    headers, bean, cup = setup(client)
    menu_id = client.post(URL, json=americano(bean, cup), headers=headers).json()["id"]

    assert client.delete(f"/api/v1/products/{bean}", headers=headers).status_code == 409

    # 레시피에서 빼면 삭제 가능
    client.put(f"{URL}{menu_id}", json={"recipe": [{"product_id": cup, "quantity": 1}]}, headers=headers)
    assert client.delete(f"/api/v1/products/{bean}", headers=headers).status_code == 200


# ---------- #57: 메뉴 분류 (category) ----------

def test_create_menu_with_category(client):
    headers, bean, cup = setup(client)
    res = client.post(URL, json={**americano(bean, cup), "category": "커피"}, headers=headers)
    assert res.status_code == 201, res.text
    assert res.json()["category"] == "커피"


def test_category_is_optional(client):
    headers, bean, cup = setup(client)
    body = client.post(URL, json=americano(bean, cup), headers=headers).json()
    assert body["category"] is None


def test_category_is_trimmed_and_blank_becomes_null(client):
    headers, bean, cup = setup(client)
    body = client.post(URL, json={**americano(bean, cup), "category": "  논커피 "}, headers=headers).json()
    assert body["category"] == "논커피"

    body = client.post(URL, json={**americano(bean, cup, name="카페라떼"), "category": "   "}, headers=headers).json()
    assert body["category"] is None


def test_category_too_long(client):
    headers, bean, cup = setup(client)
    res = client.post(URL, json={**americano(bean, cup), "category": "가" * 51}, headers=headers)
    assert res.status_code == 422
    assert client.post(URL, json={**americano(bean, cup), "category": "가" * 50}, headers=headers).status_code == 201


def test_update_and_clear_category(client):
    headers, bean, cup = setup(client)
    menu_id = client.post(URL, json={**americano(bean, cup), "category": "커피"}, headers=headers).json()["id"]

    res = client.put(f"{URL}{menu_id}", json={"category": "디저트"}, headers=headers)
    assert res.status_code == 200 and res.json()["category"] == "디저트"

    # 다른 필드만 수정하면 분류는 그대로
    res = client.put(f"{URL}{menu_id}", json={"price": 5000}, headers=headers)
    assert res.json()["category"] == "디저트"

    # null 을 보내면 분류 해제
    res = client.put(f"{URL}{menu_id}", json={"category": None}, headers=headers)
    assert res.json()["category"] is None


def test_filter_by_category(client):
    headers, bean, cup = setup(client)
    client.post(URL, json={**americano(bean, cup), "category": "커피"}, headers=headers)
    client.post(URL, json={**americano(bean, cup, name="카페라떼"), "category": "커피"}, headers=headers)
    client.post(URL, json={"name": "초코케이크", "category": "디저트"}, headers=headers)
    client.post(URL, json={"name": "시즌 메뉴"}, headers=headers)

    coffee = client.get(URL, params={"category": "커피"}, headers=headers).json()
    assert [m["name"] for m in coffee] == ["아메리카노", "카페라떼"]

    dessert = client.get(URL, params={"category": "디저트"}, headers=headers).json()
    assert [m["name"] for m in dessert] == ["초코케이크"]

    assert client.get(URL, params={"category": "에이드"}, headers=headers).json() == []
    assert len(client.get(URL, headers=headers).json()) == 4  # 필터 없으면 전체


def test_category_filter_only_my_store(client):
    a, a_bean, a_cup = setup(client, "a@geumsul.com")
    b, b_bean, b_cup = setup(client, "b@geumsul.com")
    client.post(URL, json={**americano(a_bean, a_cup), "category": "커피"}, headers=a)

    assert client.get(URL, params={"category": "커피"}, headers=b).json() == []