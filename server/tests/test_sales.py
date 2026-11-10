from tests.utils import auth_headers, owner_with_store

HEADER = "product_id,sale_date,quantity,revenue\n"


def create_product(client, headers, name="양파") -> int:
    res = client.post("/api/v1/products/", json={"name": name}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def upload(client, headers, content: bytes, filename="sales.csv"):
    return client.post(
        "/api/v1/sales/upload",
        files={"file": (filename, content, "text/csv")},
        headers=headers,
    )


def test_upload_creates_sales(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    csv_text = HEADER + f"{pid},2026-11-01,3,3000\n{pid},2026-11-02,5,5000\n"

    res = upload(client, headers, csv_text.encode())
    assert res.status_code == 200
    body = res.json()
    assert body["total_rows"] == 2
    assert body["created"] == 2 and body["updated"] == 0 and body["failed"] == 0

    sales = client.get("/api/v1/sales/", headers=headers).json()
    assert len(sales) == 2


def test_same_product_and_date_in_file_is_summed(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    csv_text = HEADER + f"{pid},2026-11-01,3,3000\n{pid},2026-11-01,2,2000\n"

    body = upload(client, headers, csv_text.encode()).json()
    assert body["created"] == 1

    sale = client.get("/api/v1/sales/", headers=headers).json()[0]
    assert sale["quantity"] == 5 and sale["revenue"] == 5000


def test_reupload_overwrites_instead_of_doubling(client):
    """같은 파일을 두 번 올려도 수량이 두 배가 되지 않는다."""
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    csv_bytes = (HEADER + f"{pid},2026-11-01,3,3000\n").encode()

    upload(client, headers, csv_bytes)
    body = upload(client, headers, csv_bytes).json()
    assert body["created"] == 0 and body["updated"] == 1

    sales = client.get("/api/v1/sales/", headers=headers).json()
    assert len(sales) == 1
    assert sales[0]["quantity"] == 3 and sales[0]["revenue"] == 3000


def test_reupload_with_corrected_value(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    upload(client, headers, (HEADER + f"{pid},2026-11-01,3,3000\n").encode())
    upload(client, headers, (HEADER + f"{pid},2026-11-01,7,7000\n").encode())

    sale = client.get("/api/v1/sales/", headers=headers).json()[0]
    assert sale["quantity"] == 7


def test_invalid_rows_are_reported(client):
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    csv_text = (
        HEADER
        + f"{pid},2026-11-01,3,3000\n"     # 2행 정상
        + f"{pid},2026/11/02,3,3000\n"     # 3행 날짜 형식 오류
        + f"{pid},2026-11-03,abc,3000\n"   # 4행 수량 형식 오류
        + f"{pid},2026-11-04,-1,3000\n"    # 5행 음수
        + "9999,2026-11-05,1,1000\n"       # 6행 없는 품목
        + "\n"                             # 빈 줄 (무시)
    )
    body = upload(client, headers, csv_text.encode()).json()
    assert body["total_rows"] == 5
    assert body["created"] == 1
    assert body["failed"] == 4
    assert [e["row"] for e in body["errors"]] == [3, 4, 5, 6]


def test_other_store_product_is_rejected(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    b_pid = create_product(client, b, name="B매장 품목")

    body = upload(client, a, (HEADER + f"{b_pid},2026-11-01,3,3000\n").encode()).json()
    assert body["created"] == 0 and body["failed"] == 1
    assert client.get("/api/v1/sales/", headers=b).json() == []


def test_missing_columns_rejected(client):
    headers = owner_with_store(client)
    res = upload(client, headers, b"product_id,sale_date,quantity\n1,2026-11-01,3\n")
    assert res.status_code == 400
    assert "revenue" in res.json()["detail"]


def test_non_csv_rejected(client):
    headers = owner_with_store(client)
    assert upload(client, headers, b"hello", filename="sales.xlsx").status_code == 400


def test_excel_utf8_bom_supported(client):
    """엑셀에서 'CSV UTF-8'로 저장하면 파일 앞에 BOM 이 붙는다."""
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    content = (HEADER + f"{pid},2026-11-01,3,3000\n").encode("utf-8-sig")

    body = upload(client, headers, content).json()
    assert body["created"] == 1 and body["failed"] == 0


def test_cp949_supported(client):
    """한국 POS기에서 내려받은 CP949(EUC-KR) 파일."""
    headers = owner_with_store(client)
    pid = create_product(client, headers)
    content = (
        "product_id,sale_date,quantity,revenue,memo\n"
        f"{pid},2026-11-01,3,3000,양파 할인\n"
    ).encode("cp949")

    body = upload(client, headers, content).json()
    assert body["created"] == 1 and body["failed"] == 0


def test_get_sales_filters(client):
    headers = owner_with_store(client)
    onion = create_product(client, headers, name="양파")
    leek = create_product(client, headers, name="대파")
    csv_text = (
        HEADER
        + f"{onion},2026-11-01,1,1000\n"
        + f"{onion},2026-11-05,2,2000\n"
        + f"{leek},2026-11-05,3,3000\n"
        + f"{onion},2026-11-10,4,4000\n"
    )
    upload(client, headers, csv_text.encode())

    res = client.get("/api/v1/sales/?from=2026-11-02&to=2026-11-09", headers=headers).json()
    assert len(res) == 2

    res = client.get(f"/api/v1/sales/?product_id={onion}", headers=headers).json()
    assert len(res) == 3

    res = client.get(f"/api/v1/sales/?from=2026-11-05&product_id={onion}", headers=headers).json()
    assert [s["quantity"] for s in res] == [4, 2]  # 최신 날짜 순


def test_get_sales_invalid_range(client):
    headers = owner_with_store(client)
    res = client.get("/api/v1/sales/?from=2026-11-10&to=2026-11-01", headers=headers)
    assert res.status_code == 400


def test_get_sales_invalid_date_format(client):
    headers = owner_with_store(client)
    assert client.get("/api/v1/sales/?from=2026/11/01", headers=headers).status_code == 422


def test_cannot_delete_other_store_sale(client):
    a = owner_with_store(client, email="a@geumsul.com")
    b = owner_with_store(client, email="b@geumsul.com")
    pid = create_product(client, a)
    upload(client, a, (HEADER + f"{pid},2026-11-01,3,3000\n").encode())
    sale_id = client.get("/api/v1/sales/", headers=a).json()[0]["id"]

    assert client.delete(f"/api/v1/sales/{sale_id}", headers=b).status_code == 404
    assert client.delete(f"/api/v1/sales/{sale_id}", headers=a).status_code == 200
    assert client.get("/api/v1/sales/", headers=a).json() == []


def test_sales_require_token(client):
    assert client.get("/api/v1/sales/").status_code == 401
    assert client.post("/api/v1/sales/upload", files={"file": ("a.csv", b"x", "text/csv")}).status_code == 401


def test_sales_without_store(client):
    headers = auth_headers(client)
    assert client.get("/api/v1/sales/", headers=headers).status_code == 404