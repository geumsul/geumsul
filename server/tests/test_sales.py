"""메뉴 판매 CSV 업로드 (#29): 판매 저장 + 레시피대로 재료 재고 차감 / 업로드 이력 (#54)."""
from tests.utils import auth_headers, owner_with_store

UPLOAD_URL = "/api/v1/sales/upload"
UPLOADS_URL = "/api/v1/sales/uploads"
SALES_URL = "/api/v1/sales/"
HEADER = "sale_date,menu_name,quantity,revenue\n"


# ---------- 헬퍼 ----------

def create_product(client, headers, name, unit="g") -> int:
    res = client.post("/api/v1/products/", json={"name": name, "unit": unit}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def receive(client, headers, product_id, amount):
    res = client.post("/api/v1/inventory/receive", json={"product_id": product_id, "amount": amount}, headers=headers)
    assert res.status_code == 200, res.text


def create_menu(client, headers, name, recipe, price=4500) -> int:
    body = {"name": name, "price": price, "recipe": recipe}
    res = client.post("/api/v1/menus/", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def stock(client, headers) -> dict:
    """{품목명: 현재 수량}"""
    return {i["product_name"]: i["quantity"] for i in client.get("/api/v1/inventory/", headers=headers).json()}


def upload(client, headers, content: bytes, filename="sales.csv"):
    return client.post(UPLOAD_URL, files={"file": (filename, content, "text/csv")}, headers=headers)


def setup(client, email="owner@geumsul.com"):
    """원두 1000g, 우유 2000ml 입고 + 아메리카노(원두 18) / 카페라떼(원두 18 + 우유 200) 등록."""
    headers = owner_with_store(client, email=email)
    bean = create_product(client, headers, "원두", "g")
    milk = create_product(client, headers, "우유", "ml")
    receive(client, headers, bean, 1000)
    receive(client, headers, milk, 2000)
    americano = create_menu(client, headers, "아메리카노", [{"product_id": bean, "quantity": 18}], price=4500)
    latte = create_menu(
        client, headers, "카페라떼",
        [{"product_id": bean, "quantity": 18}, {"product_id": milk, "quantity": 200}],
        price=5000,
    )
    return headers, {"bean": bean, "milk": milk, "americano": americano, "latte": latte}


# ---------- 업로드 + 재고 차감 ----------

def test_upload_creates_sales_and_deducts_inventory(client):
    headers, ids = setup(client)
    csv_text = HEADER + "2026-11-01,아메리카노,3,13500\n2026-11-01,카페라떼,2,10000\n"

    res = upload(client, headers, csv_text.encode())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["saved"] is True
    assert body["total"] == 2 and body["success"] == 2 and body["failed"] == 0
    assert body["created"] == 2 and body["updated"] == 0
    assert body["failures"] == []
    assert body["file_name"] == "sales.csv"
    assert body["id"] and body["uploaded_at"]

    sales = client.get(SALES_URL, headers=headers).json()
    assert sorted((s["menu_id"], s["quantity"], s["revenue"]) for s in sales) == sorted([
        (ids["americano"], 3, 13500),
        (ids["latte"], 2, 10000),
    ])
    assert all(s["product_id"] is None for s in sales)

    # 원두 18×(3+2)=90, 우유 200×2=400
    assert stock(client, headers) == {"원두": 910, "우유": 1600}


def test_inventory_logs_recorded_as_sale(client):
    headers, ids = setup(client)
    upload(client, headers, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode())

    logs = client.get(f"/api/v1/inventory/logs?product_id={ids['bean']}", headers=headers).json()
    sale_logs = [l for l in logs if l["change_type"] == "SALE"]
    assert len(sale_logs) == 1
    assert sale_logs[0]["amount"] == -54 and sale_logs[0]["after_quantity"] == 946
    assert "2026-11-01" in sale_logs[0]["notes"]


def test_korean_headers_and_cp949(client):
    """POS·엑셀에서 받은 한글 헤더 + CP949 파일, 금액에 쉼표."""
    headers, _ = setup(client)
    content = (
        "판매일자,메뉴명,판매수량,판매금액\n"
        '2026-11-01,아메리카노,3,"13,500"\n'
    ).encode("cp949")

    body = upload(client, headers, content).json()
    assert body["saved"] is True and body["created"] == 1
    assert client.get(SALES_URL, headers=headers).json()[0]["revenue"] == 13500


def test_excel_utf8_bom_supported(client):
    headers, _ = setup(client)
    content = (HEADER + "2026-11-01,아메리카노,3,13500\n").encode("utf-8-sig")

    body = upload(client, headers, content).json()
    assert body["saved"] is True and body["created"] == 1


def test_revenue_optional_uses_menu_price(client):
    headers, ids = setup(client)
    create_menu(client, headers, "시즌 메뉴", [], price=None)
    csv_text = (
        "sale_date,menu_name,quantity\n"
        "2026-11-01,아메리카노,2\n"      # 4500 × 2
        "2026-11-01,시즌 메뉴,2\n"       # 가격 없음 → 0
    )

    body = upload(client, headers, csv_text.encode()).json()
    assert body["saved"] is True
    sales = {s["menu_id"]: s["revenue"] for s in client.get(SALES_URL, headers=headers).json()}
    assert sales[ids["americano"]] == 9000
    assert 0 in sales.values()


def test_same_menu_and_date_in_file_is_summed(client):
    headers, _ = setup(client)
    csv_text = HEADER + "2026-11-01,아메리카노,3,13500\n2026-11-01,아메리카노,2,9000\n"

    body = upload(client, headers, csv_text.encode()).json()
    assert body["created"] == 1

    sale = client.get(SALES_URL, headers=headers).json()[0]
    assert sale["quantity"] == 5 and sale["revenue"] == 22500
    assert stock(client, headers)["원두"] == 910


def test_menu_without_recipe_saves_sale_only(client):
    headers, _ = setup(client)
    create_menu(client, headers, "쿠키", [], price=3000)

    body = upload(client, headers, (HEADER + "2026-11-01,쿠키,4,12000\n").encode()).json()
    assert body["saved"] is True and body["created"] == 1
    assert stock(client, headers) == {"원두": 1000, "우유": 2000}


# ---------- 재업로드 (중복 처리) ----------

def test_reupload_does_not_double_deduct(client):
    """같은 파일을 두 번 올려도 판매·재고 모두 한 번만 반영된다."""
    headers, _ = setup(client)
    csv_bytes = (HEADER + "2026-11-01,아메리카노,3,13500\n").encode()

    upload(client, headers, csv_bytes)
    body = upload(client, headers, csv_bytes).json()
    assert body["saved"] is True
    assert body["created"] == 0 and body["updated"] == 1

    sales = client.get(SALES_URL, headers=headers).json()
    assert len(sales) == 1 and sales[0]["quantity"] == 3
    assert stock(client, headers)["원두"] == 946  # 1000 - 54, 두 번 빠지지 않음


def test_reupload_with_corrected_quantity_applies_difference(client):
    headers, _ = setup(client)
    upload(client, headers, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode())
    assert stock(client, headers)["원두"] == 946

    upload(client, headers, (HEADER + "2026-11-01,아메리카노,5,22500\n").encode())  # 2잔 늘림
    assert stock(client, headers)["원두"] == 910

    upload(client, headers, (HEADER + "2026-11-01,아메리카노,2,9000\n").encode())   # 3잔 줄임 → 되돌림
    assert stock(client, headers)["원두"] == 964
    assert client.get(SALES_URL, headers=headers).json()[0]["quantity"] == 2


# ---------- 실패하면 하나도 안 바뀜 ----------

def test_unknown_menu_rejects_whole_file(client):
    headers, _ = setup(client)
    csv_text = (
        HEADER
        + "2026-11-01,아메리카노,3,13500\n"   # 2행 정상
        + "2026-11-01,없는메뉴,1,1000\n"      # 3행 없는 메뉴
    )

    res = upload(client, headers, csv_text.encode())
    assert res.status_code == 200
    body = res.json()
    assert body["saved"] is False
    assert body["created"] == 0 and body["updated"] == 0 and body["failed"] == 1
    failure = body["failures"][0]
    assert failure["row"] == 3 and "없는메뉴" in failure["reason"]
    assert failure["content"] == "2026-11-01,없는메뉴,1,1000"
    assert failure["hint"]

    assert client.get(SALES_URL, headers=headers).json() == []
    assert stock(client, headers) == {"원두": 1000, "우유": 2000}


def test_invalid_rows_are_reported_and_nothing_saved(client):
    headers, _ = setup(client)
    csv_text = (
        HEADER
        + "2026-11-01,아메리카노,3,13500\n"   # 2행 정상
        + "11-02-2026,아메리카노,3,13500\n"   # 3행 날짜 형식 오류
        + "2026-11-03,아메리카노,abc,13500\n" # 4행 수량 형식 오류
        + "2026-11-04,아메리카노,-1,4500\n"   # 5행 음수
        + "2026-11-05,,1,4500\n"              # 6행 메뉴 이름 없음
        + "\n"                                # 빈 줄 (무시)
    )
    body = upload(client, headers, csv_text.encode()).json()
    assert body["saved"] is False
    assert body["total"] == 5 and body["success"] == 0
    assert body["failed"] == 4
    assert [e["row"] for e in body["failures"]] == [3, 4, 5, 6]

    assert client.get(SALES_URL, headers=headers).json() == []
    assert stock(client, headers) == {"원두": 1000, "우유": 2000}


# ---------- 재고 기록이 모자라도 판매는 저장 (#185) ----------

def test_insufficient_stock_saves_sales_with_warning(client):
    headers, ids = setup(client)
    # 카페라떼 6잔 = 원두 108g(재고 1000, 충분) + 우유 1200ml / 아메리카노 50잔 = 원두 900g → 원두 합 1008g > 1000g
    csv_text = HEADER + "2026-11-01,아메리카노,50,225000\n2026-11-01,카페라떼,6,30000\n"
    res = upload(client, headers, csv_text.encode())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["saved"] is True and body["created"] == 2
    assert body["warnings"] == [{
        "product_id": ids["bean"], "product_name": "원두", "unit": "g",
        "recorded_stock": 1000, "required": 1008, "shortage": 8,
    }]
    assert "재고를 0으로 맞췄습니다" in body["message"]

    # 판매는 모두 저장, 원두는 0, 우유는 정상 차감 (2000 − 1200)
    sales = client.get(SALES_URL, headers=headers).json()
    assert sorted((s["menu_id"], s["quantity"]) for s in sales) == sorted([(ids["americano"], 50), (ids["latte"], 6)])
    assert stock(client, headers) == {"원두": 0, "우유": 800}


def test_insufficient_stock_log_is_marked(client):
    headers, ids = setup(client)
    upload(client, headers, (HEADER + "2026-11-01,아메리카노,100,450000\n").encode())

    logs = client.get("/api/v1/inventory/logs", headers=headers).json()
    sale_logs = [log for log in logs if log["change_type"] == "SALE"]
    assert len(sale_logs) == 1
    [log] = sale_logs
    assert log["amount"] == -1000 and log["after_quantity"] == 0  # 기록상 재고만큼만 뺌
    assert log["notes"].startswith("판매 차감(재고 부족)")
    assert "기록상 재고 1000, 필요 1800, 부족 800" in log["notes"]


def test_no_warning_when_stock_is_enough(client):
    headers, _ = setup(client)
    body = upload(client, headers, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode()).json()
    assert body["warnings"] == []
    assert body["message"] == "판매 데이터 업로드가 완료되었습니다."


def test_product_without_inventory_row_warns_and_stays_zero(client):
    headers = owner_with_store(client)
    syrup = create_product(client, headers, "시럽", "ml")  # 입고한 적 없음 (재고 행 없음)
    create_menu(client, headers, "바닐라라떼", [{"product_id": syrup, "quantity": 20}])

    body = upload(client, headers, (HEADER + "2026-11-01,바닐라라떼,2,10000\n").encode()).json()
    assert body["saved"] is True
    assert [(w["product_name"], w["recorded_stock"], w["required"], w["shortage"]) for w in body["warnings"]] == [
        ("시럽", 0, 40, 40)
    ]
    assert stock(client, headers) == {"시럽": 0}


def test_zero_stock_after_shortage_shows_on_dashboard(client):
    headers = owner_with_store(client)
    res = client.post("/api/v1/products/", json={"name": "원두", "unit": "g", "safety_stock": 300}, headers=headers)
    bean = res.json()["id"]
    receive(client, headers, bean, 1000)
    create_menu(client, headers, "아메리카노", [{"product_id": bean, "quantity": 18}])
    upload(client, headers, (HEADER + "2026-11-01,아메리카노,100,450000\n").encode())

    shortages = client.get("/api/v1/dashboard/summary", headers=headers).json()["shortages"]
    assert [(s["name"], s["stock"], s["safety_stock"]) for s in shortages] == [("원두", 0, 300)]


def test_deleted_menu_is_rejected(client):
    headers, ids = setup(client)
    client.delete(f"/api/v1/menus/{ids['americano']}", headers=headers)

    body = upload(client, headers, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode()).json()
    assert body["saved"] is False and body["failed"] == 1


def test_other_store_menu_is_rejected(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b, _ = setup(client, email="b@geumsul.com")  # 아메리카노는 B 매장에만 있음

    body = upload(client, a, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode()).json()
    assert body["saved"] is False and body["failed"] == 1
    assert client.get(SALES_URL, headers=b).json() == []
    assert stock(client, b) == {"원두": 1000, "우유": 2000}


def test_missing_columns_rejected(client):
    headers, _ = setup(client)
    res = upload(client, headers, b"sale_date,quantity\n2026-11-01,3\n")
    assert res.status_code == 400
    assert "menu_name" in res.json()["detail"]


def test_non_csv_rejected(client):
    headers, _ = setup(client)
    assert upload(client, headers, b"hello", filename="sales.xlsx").status_code == 400


# ---------- 업로드 이력 (#54) ----------

def test_upload_history_lists_all_uploads_newest_first(client):
    headers, _ = setup(client)
    first = upload(client, headers, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode(), filename="nov01.csv").json()
    second = upload(client, headers, (HEADER + "2026-11-02,없는메뉴,1,1000\n").encode(), filename="nov02.csv").json()

    history = client.get(UPLOADS_URL, headers=headers).json()
    assert [h["id"] for h in history] == [second["id"], first["id"]]  # 최신순
    assert [(h["file_name"], h["saved"], h["total"], h["success"], h["failed"]) for h in history] == [
        ("nov02.csv", False, 1, 0, 1),   # 저장 안 된 업로드도 이력에 남음
        ("nov01.csv", True, 1, 1, 0),
    ]
    assert all(h["uploaded_at"] for h in history)


def test_upload_history_limit(client):
    headers, _ = setup(client)
    for day in range(1, 4):
        upload(client, headers, (HEADER + f"2026-11-0{day},아메리카노,1,4500\n").encode())

    assert len(client.get(f"{UPLOADS_URL}?limit=2", headers=headers).json()) == 2
    assert client.get(f"{UPLOADS_URL}?limit=0", headers=headers).status_code == 422


def test_rejected_requests_are_not_in_history(client):
    """헤더 오류(400)는 이력에 남지 않는다. 재고 부족은 #185부터 저장되므로 이력에 남는다."""
    headers, _ = setup(client)
    assert upload(client, headers, b"sale_date,quantity\n2026-11-01,3\n").status_code == 400
    assert client.get(UPLOADS_URL, headers=headers).json() == []

    assert upload(client, headers, (HEADER + "2026-11-01,아메리카노,100,450000\n").encode()).status_code == 200
    assert [u["saved"] for u in client.get(UPLOADS_URL, headers=headers).json()] == [True]


def test_upload_history_only_my_store(client):
    a, _ = setup(client, email="a@geumsul.com")
    b, _ = setup(client, email="b@geumsul.com")
    upload(client, a, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode())

    assert client.get(UPLOADS_URL, headers=b).json() == []
    assert len(client.get(UPLOADS_URL, headers=a).json()) == 1


# ---------- 조회 ----------

def test_get_sales_filters(client):
    headers, ids = setup(client)
    receive(client, headers, ids["bean"], 1000)
    csv_text = (
        HEADER
        + "2026-11-01,아메리카노,1,4500\n"
        + "2026-11-05,아메리카노,2,9000\n"
        + "2026-11-05,카페라떼,3,15000\n"
        + "2026-11-10,아메리카노,4,18000\n"
    )
    assert upload(client, headers, csv_text.encode()).json()["saved"] is True

    res = client.get(f"{SALES_URL}?from=2026-11-02&to=2026-11-09", headers=headers).json()
    assert len(res) == 2

    res = client.get(f"{SALES_URL}?menu_id={ids['americano']}", headers=headers).json()
    assert len(res) == 3

    res = client.get(f"{SALES_URL}?from=2026-11-05&menu_id={ids['americano']}", headers=headers).json()
    assert [s["quantity"] for s in res] == [4, 2]  # 최신 날짜 순


def test_get_sales_invalid_range(client):
    headers = owner_with_store(client)
    res = client.get(f"{SALES_URL}?from=2026-11-10&to=2026-11-01", headers=headers)
    assert res.status_code == 400


def test_get_sales_invalid_date_format(client):
    headers = owner_with_store(client)
    assert client.get(f"{SALES_URL}?from=2026/11/01", headers=headers).status_code == 422


# ---------- 삭제 ----------

def test_delete_sale_restores_inventory(client):
    headers, _ = setup(client)
    upload(client, headers, (HEADER + "2026-11-01,카페라떼,2,10000\n").encode())
    assert stock(client, headers) == {"원두": 964, "우유": 1600}

    sale_id = client.get(SALES_URL, headers=headers).json()[0]["id"]
    assert client.delete(f"{SALES_URL}{sale_id}", headers=headers).status_code == 200
    assert client.get(SALES_URL, headers=headers).json() == []
    assert stock(client, headers) == {"원두": 1000, "우유": 2000}


def test_cannot_delete_other_store_sale(client):
    a, _ = setup(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    upload(client, a, (HEADER + "2026-11-01,아메리카노,3,13500\n").encode())
    sale_id = client.get(SALES_URL, headers=a).json()[0]["id"]

    assert client.delete(f"{SALES_URL}{sale_id}", headers=b).status_code == 404
    assert len(client.get(SALES_URL, headers=a).json()) == 1
    assert stock(client, a)["원두"] == 946


# ---------- 인증 ----------

def test_sales_require_token(client):
    assert client.get(SALES_URL).status_code == 401
    assert client.get(UPLOADS_URL).status_code == 401
    assert client.post(UPLOAD_URL, files={"file": ("a.csv", b"x", "text/csv")}).status_code == 401


def test_sales_without_store(client):
    headers = auth_headers(client)
    assert client.get(SALES_URL, headers=headers).status_code == 404