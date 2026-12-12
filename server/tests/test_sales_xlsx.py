"""판매 업로드 엑셀(.xlsx) + 열 지정 + 미리보기 (#173)."""
import io
from datetime import date, datetime

from openpyxl import Workbook

from tests.test_sales import HEADER, SALES_URL, UPLOADS_URL, stock
from tests.test_sales import setup as setup_store

UPLOAD_URL = "/api/v1/sales/upload"
PREVIEW_URL = "/api/v1/sales/upload/preview"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ---------- 헬퍼 ----------

def make_xlsx(rows: list[list], sheet_title: str = "판매") -> bytes:
    """첫 시트에 rows 를 그대로 쓴 xlsx. 두 번째 시트는 읽지 않는지 확인용."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title
    for row in rows:
        sheet.append(row)
    other = workbook.create_sheet("다른시트")
    other.append(["판매일자", "메뉴명", "판매수량"])
    other.append(["2026-11-30", "카페라떼", 999])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def upload_file(client, headers, content: bytes, filename="sales.xlsx", **columns):
    content_type = XLSX_TYPE if filename.lower().endswith(".xlsx") else "text/csv"
    return client.post(
        UPLOAD_URL, files={"file": (filename, content, content_type)}, data=columns, headers=headers
    )


def preview_file(client, headers, content: bytes, filename="sales.xlsx"):
    content_type = XLSX_TYPE if filename.lower().endswith(".xlsx") else "text/csv"
    return client.post(PREVIEW_URL, files={"file": (filename, content, content_type)}, headers=headers)


POS_ROWS = [  # POS 엑셀처럼 열 이름이 기존과 다름 (날짜는 날짜 셀, 수량은 숫자 셀)
    ["매출일자", "상품명", "판매개수", "실판매금액"],
    [datetime(2026, 11, 1), "아메리카노", 3, 13500],
    [datetime(2026, 11, 1), "카페라떼", 2.0, 10000],
]
POS_COLUMNS = {"date_column": "매출일자", "menu_column": "상품명", "quantity_column": "판매개수"}


# ---------- xlsx 업로드 ----------

def test_xlsx_upload_saves_sales_and_deducts_inventory(client):
    """기본 열 이름 xlsx → CSV 와 똑같이 저장 + 재고 차감. 날짜 셀·2.0 같은 숫자 셀도 처리."""
    headers, ids = setup_store(client)
    content = make_xlsx([
        ["판매일자", "메뉴명", "판매수량", "판매금액"],
        [datetime(2026, 11, 1, 0, 0), "아메리카노", 3, 13500],
        [date(2026, 11, 1), "카페라떼", 2.0, None],  # 금액 빈 칸 → 메뉴 가격 × 수량
        [None, None, None, None],                     # 빈 줄은 건너뜀
    ])

    res = upload_file(client, headers, content)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["saved"] is True
    assert (body["total"], body["success"], body["failed"]) == (2, 2, 0)
    assert body["file_name"] == "sales.xlsx"

    sales = client.get(SALES_URL, headers=headers).json()
    assert sorted((s["menu_id"], s["sale_date"], s["quantity"], s["revenue"]) for s in sales) == sorted([
        (ids["americano"], "2026-11-01", 3, 13500),
        (ids["latte"], "2026-11-01", 2, 10000),
    ])
    assert stock(client, headers) == {"원두": 910, "우유": 1600}  # 두 번째 시트(999잔)는 안 읽음


def test_xlsx_uppercase_extension(client):
    headers, _ = setup_store(client)
    content = make_xlsx([["판매일자", "메뉴명", "판매수량"], ["2026-11-01", "아메리카노", 1]])
    assert upload_file(client, headers, content, filename="SALES.XLSX").json()["saved"] is True


def test_xlsx_failure_row_is_sheet_row_number(client):
    """잘못된 줄 번호 = 시트 행 번호 (1행 헤더). 하나라도 틀리면 아무것도 저장 안 함."""
    headers, _ = setup_store(client)
    content = make_xlsx([
        ["판매일자", "메뉴명", "판매수량"],
        [datetime(2026, 11, 1), "아메리카노", 3],
        [None, None, None],                            # 3행 빈 줄
        [datetime(2026, 11, 1), "없는메뉴", 1],          # 4행
    ])

    body = upload_file(client, headers, content).json()
    assert body["saved"] is False
    assert [f["row"] for f in body["failures"]] == [4]
    assert body["failures"][0]["content"] == "2026-11-01,없는메뉴,1"
    assert client.get(SALES_URL, headers=headers).json() == []


def test_broken_xlsx_rejected(client):
    headers, _ = setup_store(client)
    res = upload_file(client, headers, b"not a zip")
    assert res.status_code == 400
    assert "엑셀 파일을 읽을 수 없습니다" in res.json()["detail"]


def test_unsupported_extension_rejected(client):
    headers, _ = setup_store(client)
    res = upload_file(client, headers, b"a,b\n1,2\n", filename="sales.txt")
    assert res.status_code == 400
    assert res.json()["detail"] == "CSV 또는 엑셀(.xlsx) 파일만 업로드 가능합니다."


# ---------- 열 지정 ----------

def test_different_column_names_need_mapping(client):
    """열 이름이 다르면 지정 없이는 400(필수 컬럼 없음), 지정하면 저장."""
    headers, ids = setup_store(client)
    content = make_xlsx(POS_ROWS)

    res = upload_file(client, headers, content)
    assert res.status_code == 400
    assert "필수 컬럼이 없습니다" in res.json()["detail"]

    body = upload_file(client, headers, content, **POS_COLUMNS).json()
    assert body["saved"] is True and body["created"] == 2
    # 금액 열(실판매금액)은 지정 안 받음 → 자동으로 못 찾아서 메뉴 가격 × 수량
    revenues = {s["menu_id"]: s["revenue"] for s in client.get(SALES_URL, headers=headers).json()}
    assert revenues == {ids["americano"]: 4500 * 3, ids["latte"]: 5000 * 2}


def test_partial_mapping_rest_is_automatic(client):
    """보낸 필드만 지정, 나머지는 기존 이름으로 자동."""
    headers, _ = setup_store(client)
    content = "판매일자,상품명,판매수량\n2026-11-01,아메리카노,3\n".encode()
    body = upload_file(client, headers, content, filename="pos.csv", menu_column="상품명").json()
    assert body["saved"] is True and body["created"] == 1


def test_mapping_works_for_csv_too(client):
    headers, _ = setup_store(client)
    content = "매출일자,상품명,판매개수\n2026-11-01,아메리카노,3\n".encode()
    body = upload_file(client, headers, content, filename="pos.csv", **POS_COLUMNS).json()
    assert body["saved"] is True


def test_mapped_column_not_in_file_400(client):
    headers, _ = setup_store(client)
    res = upload_file(client, headers, make_xlsx(POS_ROWS), date_column="매출일자X", menu_column="상품명",
                      quantity_column="판매개수")
    assert res.status_code == 400
    assert res.json()["detail"] == "지정한 열이 파일에 없습니다: 판매일자(매출일자X)"
    assert client.get(UPLOADS_URL, headers=headers).json() == []  # 이력도 안 남음


def test_same_column_twice_400(client):
    headers, _ = setup_store(client)
    res = upload_file(client, headers, make_xlsx(POS_ROWS), date_column="매출일자", menu_column="상품명",
                      quantity_column="상품명")
    assert res.status_code == 400
    assert res.json()["detail"] == "같은 열을 두 항목에 지정했습니다: 상품명"


def test_auto_does_not_reuse_mapped_column(client):
    """직접 지정한 열을 다른 항목이 자동으로 또 고르지 않는다 → 그 항목은 필수 컬럼 없음 400."""
    headers, _ = setup_store(client)
    content = "판매일자,메뉴명,판매수량\n2026-11-01,아메리카노,3\n".encode()
    res = upload_file(client, headers, content, filename="s.csv", menu_column="판매수량")
    assert res.status_code == 400
    assert "quantity" in res.json()["detail"]


# ---------- 기존 CSV 회귀 ----------

def test_csv_upload_unchanged_with_blank_column_fields(client):
    """화면이 빈 값을 보내도 지정 안 한 것으로 보고, 기존 CSV 업로드와 같은 결과·응답 형식."""
    headers, ids = setup_store(client)
    content = (HEADER + "2026-11-01,아메리카노,3,13500\n").encode()
    res = upload_file(client, headers, content, filename="sales.csv", date_column="", menu_column=" ",
                      quantity_column="")
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"id", "file_name", "uploaded_at", "saved", "total", "success", "failed",
                         "message", "created", "updated", "failures", "unmatched",  # unmatched 는 #174에서 추가
                         "warnings"}  # warnings 는 #185에서 추가
    assert body["saved"] is True and body["created"] == 1
    assert stock(client, headers) == {"원두": 946, "우유": 2000}


# ---------- 미리보기 ----------

def test_preview_xlsx_columns_rows_and_suggestion(client):
    headers, _ = setup_store(client)
    rows = [["매출일자", "상품명", "판매수량", "실판매금액"]]
    rows += [[datetime(2026, 11, d), "아메리카노", d, 4500 * d] for d in range(1, 8)]  # 7줄
    rows.insert(3, [None, None, None, None])  # 빈 줄은 세지 않음

    res = preview_file(client, headers, make_xlsx(rows, sheet_title="Sheet1"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["file_name"] == "sales.xlsx"
    assert body["sheet_name"] == "Sheet1"
    assert body["columns"] == ["매출일자", "상품명", "판매수량", "실판매금액"]
    assert body["total_rows"] == 7
    assert len(body["rows"]) == 5
    assert body["rows"][0] == ["2026-11-01", "아메리카노", "1", "4500"]
    assert body["suggested"] == {"date_column": None, "menu_column": None, "quantity_column": "판매수량"}


def test_preview_csv_and_nothing_saved(client):
    headers, _ = setup_store(client)
    content = (HEADER + "2026-11-01,아메리카노,3,13500\n2026-11-02,카페라떼\n").encode()
    body = preview_file(client, headers, content, filename="sales.csv").json()
    assert body["sheet_name"] is None
    assert body["columns"] == ["sale_date", "menu_name", "quantity", "revenue"]
    assert body["rows"] == [["2026-11-01", "아메리카노", "3", "13500"], ["2026-11-02", "카페라떼", "", ""]]
    assert body["suggested"] == {"date_column": "sale_date", "menu_column": "menu_name", "quantity_column": "quantity"}

    assert client.get(UPLOADS_URL, headers=headers).json() == []  # 업로드 이력 없음
    assert client.get(SALES_URL, headers=headers).json() == []
    assert stock(client, headers) == {"원두": 1000, "우유": 2000}


def test_preview_rejects_empty_and_unsupported(client):
    headers, _ = setup_store(client)
    assert preview_file(client, headers, b"", filename="empty.csv").status_code == 400
    assert preview_file(client, headers, make_xlsx([]), filename="empty.xlsx").status_code == 400  # 빈 첫 시트
    assert preview_file(client, headers, b"not a zip", filename="bad.xlsx").status_code == 400
    assert preview_file(client, headers, b"a\n", filename="sales.txt").status_code == 400


def test_preview_requires_login(client):
    res = client.post(PREVIEW_URL, files={"file": ("s.csv", HEADER.encode(), "text/csv")})
    assert res.status_code == 401
