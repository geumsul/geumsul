"""POS 메뉴 이름(별칭) 연결 + 추천 (#174)."""
import json
import logging

import httpx
import pytest

from app.core.config import settings
from app.services import gemini_client
from tests.test_sales import SALES_URL, stock
from tests.test_sales import setup as setup_store

UPLOAD_URL = "/api/v1/sales/upload"
ALIASES_URL = "/api/v1/menu-aliases/"
SUGGEST_URL = "/api/v1/menu-aliases/suggest"
FAKE_KEY = "test-gemini-key-do-not-log"

POS_CSV = (
    "판매일자,메뉴명,판매수량\n"
    "2026-11-01,아이스 아메리카노,3\n"
    "2026-11-01,바닐라빈 라떼,1\n"
    "2026-11-02,아이스 아메리카노,2\n"
)


# ---------- 헬퍼 ----------

def upload(client, headers, text: str = POS_CSV):
    return client.post(UPLOAD_URL, files={"file": ("pos.csv", text.encode(), "text/csv")}, headers=headers).json()


def save_aliases(client, headers, *pairs):
    return client.post(ALIASES_URL, json={"items": [{"alias": a, "menu_id": m} for a, m in pairs]}, headers=headers)


def suggest(client, headers, *names):
    res = client.post(SUGGEST_URL, json={"names": list(names)}, headers=headers)
    assert res.status_code == 200, res.text
    return {s["name"]: s for s in res.json()["suggestions"]}


@pytest.fixture
def no_gemini(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")


@pytest.fixture
def fake_gemini(monkeypatch):
    """Gemini REST 호출을 가짜로 바꾼다. calls 에 보낸 요청이 쌓이고, reply 로 응답을 정한다."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", FAKE_KEY)
    state = {"calls": [], "reply": None}

    def fake_post(url, json=None, headers=None, timeout=None):
        state["calls"].append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        reply = state["reply"]
        if isinstance(reply, Exception):
            raise reply
        request = httpx.Request("POST", url)
        if isinstance(reply, int):
            return httpx.Response(reply, json={"error": "x"}, request=request)
        body = {"candidates": [{"content": {"parts": [{"text": reply}]}}]}
        return httpx.Response(200, json=body, request=request)

    monkeypatch.setattr(gemini_client.httpx, "post", fake_post)
    return state


# ---------- 업로드: 미매칭 목록 ----------

def test_upload_lists_unmatched_names_with_rows_and_quantity(client):
    headers, _ = setup_store(client)
    body = upload(client, headers)
    assert body["saved"] is False
    assert body["unmatched"] == [
        {"name": "아이스 아메리카노", "rows": [2, 4], "quantity": 5},
        {"name": "바닐라빈 라떼", "rows": [3], "quantity": 1},
    ]
    assert len(body["failures"]) == 3  # 기존 failures 도 그대로


def test_matched_upload_has_empty_unmatched(client):
    headers, _ = setup_store(client)
    body = upload(client, headers, "판매일자,메뉴명,판매수량\n2026-11-01,아메리카노,1\n")
    assert body["saved"] is True and body["unmatched"] == []


# ---------- 확인(저장) 후 재처리 ----------

def test_confirm_alias_then_reupload_saves_sales(client):
    headers, ids = setup_store(client)
    assert upload(client, headers)["saved"] is False

    res = save_aliases(client, headers, ("아이스 아메리카노", ids["americano"]), ("바닐라빈 라떼", ids["latte"]))
    assert res.status_code == 201, res.text
    assert {(a["alias"], a["menu_name"]) for a in res.json()} == {("아이스 아메리카노", "아메리카노"), ("바닐라빈 라떼", "카페라떼")}

    body = upload(client, headers)  # 같은 파일 다시 처리
    assert body["saved"] is True and body["unmatched"] == [] and body["created"] == 3
    sales = {(s["menu_id"], s["sale_date"]): s["quantity"] for s in client.get(SALES_URL, headers=headers).json()}
    assert sales == {(ids["americano"], "2026-11-01"): 3, (ids["latte"], "2026-11-01"): 1, (ids["americano"], "2026-11-02"): 2}
    # 원두 18×(3+1+2)=108, 우유 200×1
    assert stock(client, headers) == {"원두": 892, "우유": 1800}


def test_alias_ignores_case_and_surrounding_spaces(client):
    headers, ids = setup_store(client)
    assert save_aliases(client, headers, ("  Iced Americano ", ids["americano"])).status_code == 201

    body = upload(client, headers, "판매일자,메뉴명,판매수량\n2026-11-01,ICED AMERICANO,2\n2026-11-02,iced americano,1\n")
    assert body["saved"] is True

    # 대소문자만 다른 별칭은 같은 별칭 → 새로 만들지 않고 고른 메뉴로 바뀜
    assert save_aliases(client, headers, ("ICED americano", ids["latte"])).status_code == 201
    aliases = client.get(ALIASES_URL, headers=headers).json()
    assert [(a["alias"], a["menu_id"]) for a in aliases] == [("ICED americano", ids["latte"])]


def test_exact_menu_name_first_then_alias(client):
    """메뉴 이름과 정확히 같으면 그 메뉴, 별칭은 정확히 일치하지 않을 때만."""
    headers, ids = setup_store(client)
    save_aliases(client, headers, ("americano", ids["latte"]))
    body = upload(client, headers, "판매일자,메뉴명,판매수량\n2026-11-01,아메리카노,1\n2026-11-01,Americano,2\n")
    assert body["saved"] is True
    sales = {s["menu_id"]: s["quantity"] for s in client.get(SALES_URL, headers=headers).json()}
    assert sales == {ids["americano"]: 1, ids["latte"]: 2}


def test_alias_validation(client):
    headers, ids = setup_store(client)
    # 메뉴 이름과 똑같은 별칭은 필요 없음
    res = save_aliases(client, headers, ("아메리카노", ids["latte"]))
    assert res.status_code == 400 and "이미 메뉴 이름" in res.json()["detail"]
    # 한 요청에서 같은 이름을 서로 다른 메뉴에
    res = save_aliases(client, headers, ("아아", ids["americano"]), (" 아아", ids["latte"]))
    assert res.status_code == 400
    # 없는 메뉴
    assert save_aliases(client, headers, ("아아", 99999)).status_code == 404
    # 빈 이름·빈 목록
    assert save_aliases(client, headers, ("   ", ids["americano"])).status_code == 422
    assert client.post(ALIASES_URL, json={"items": []}, headers=headers).status_code == 422
    assert client.get(ALIASES_URL, headers=headers).json() == []


def test_alias_of_inactive_menu_is_not_used(client):
    headers, ids = setup_store(client)
    save_aliases(client, headers, ("아아", ids["americano"]))
    client.delete(f"/api/v1/menus/{ids['americano']}", headers=headers)

    body = upload(client, headers, "판매일자,메뉴명,판매수량\n2026-11-01,아아,1\n")
    assert body["saved"] is False and body["unmatched"][0]["name"] == "아아"
    assert len(client.get(ALIASES_URL, headers=headers).json()) == 1  # 목록에는 남아 있음


def test_list_filter_and_delete(client):
    headers, ids = setup_store(client)
    save_aliases(client, headers, ("아아", ids["americano"]), ("바라", ids["latte"]))
    only_latte = client.get(ALIASES_URL, params={"menu_id": ids["latte"]}, headers=headers).json()
    assert [a["alias"] for a in only_latte] == ["바라"]

    assert client.delete(f"{ALIASES_URL}{only_latte[0]['id']}", headers=headers).status_code == 200
    assert [a["alias"] for a in client.get(ALIASES_URL, headers=headers).json()] == ["아아"]
    assert client.delete(f"{ALIASES_URL}{only_latte[0]['id']}", headers=headers).status_code == 404


# ---------- 다른 매장 격리 ----------

def test_aliases_are_isolated_per_store(client):
    headers_a, ids_a = setup_store(client, email="a@geumsul.com")
    headers_b, ids_b = setup_store(client, email="b@geumsul.com")
    alias_id = save_aliases(client, headers_a, ("아이스 아메리카노", ids_a["americano"])).json()[0]["id"]

    # B 매장 업로드에는 A 의 별칭이 안 쓰임
    body = upload(client, headers_b, "판매일자,메뉴명,판매수량\n2026-11-01,아이스 아메리카노,1\n")
    assert body["saved"] is False and body["unmatched"][0]["name"] == "아이스 아메리카노"
    # B 는 A 의 별칭을 못 보고, 못 지우고, A 의 메뉴에 연결하지 못함
    assert client.get(ALIASES_URL, headers=headers_b).json() == []
    assert client.delete(f"{ALIASES_URL}{alias_id}", headers=headers_b).status_code == 404
    assert save_aliases(client, headers_b, ("아아", ids_a["americano"])).status_code == 404
    # B 도 같은 이름을 자기 메뉴에 연결할 수 있음 (매장별 유니크)
    assert save_aliases(client, headers_b, ("아이스 아메리카노", ids_b["latte"])).status_code == 201


def test_requires_login(client):
    assert client.get(ALIASES_URL).status_code == 401
    assert client.post(SUGGEST_URL, json={"names": ["아아"]}).status_code == 401


# ---------- 추천: 유사도 ----------

def test_suggest_similarity_without_key(client, no_gemini):
    headers, ids = setup_store(client)
    result = suggest(client, headers, "아이스 아메리카노", "카페 라떼", "치즈케이크")

    assert result["아이스 아메리카노"]["menu_id"] == ids["americano"]
    assert result["아이스 아메리카노"]["method"] == "similarity"
    assert "유사도" in result["아이스 아메리카노"]["reason"]
    assert result["카페 라떼"]["menu_id"] == ids["latte"]
    assert result["치즈케이크"]["menu_id"] is None and result["치즈케이크"]["method"] == "similarity"


def test_suggest_similarity_uses_existing_aliases(client, no_gemini):
    headers, ids = setup_store(client)
    save_aliases(client, headers, ("바닐라빈 라떼", ids["latte"]))
    result = suggest(client, headers, "바닐라빈 라떼 L")
    assert result["바닐라빈 라떼 L"]["menu_id"] == ids["latte"]
    assert "기존 별칭" in result["바닐라빈 라떼 L"]["reason"]


def test_suggest_does_not_save_anything(client, no_gemini):
    headers, _ = setup_store(client)
    suggest(client, headers, "아이스 아메리카노")
    assert client.get(ALIASES_URL, headers=headers).json() == []
    assert upload(client, headers)["saved"] is False


# ---------- 추천: Gemini (mock) ----------

def test_suggest_uses_gemini_and_drops_unknown_menu(client, fake_gemini):
    headers, ids = setup_store(client)
    fake_gemini["reply"] = json.dumps({"results": [
        {"pos_name": "바닐라빈 라떼", "menu": "카페라떼", "reason": "라떼 종류라서"},
        {"pos_name": "아이스 아메리카노", "menu": "없는 메뉴", "reason": "지어낸 답"},  # 목록에 없음 → 버림
        {"pos_name": "물어보지 않은 이름", "menu": "아메리카노", "reason": "x"},       # 무시
    ]}, ensure_ascii=False)

    result = suggest(client, headers, "바닐라빈 라떼", "아이스 아메리카노")
    assert result["바닐라빈 라떼"] == {"name": "바닐라빈 라떼", "menu_id": ids["latte"], "menu_name": "카페라떼",
                                   "reason": "라떼 종류라서", "method": "ai"}
    assert result["아이스 아메리카노"]["method"] == "similarity"  # 버린 답은 유사도로 대체
    assert result["아이스 아메리카노"]["menu_id"] == ids["americano"]
    assert set(result) == {"바닐라빈 라떼", "아이스 아메리카노"}

    # 보낸 요청: 모델 주소, 키는 헤더로만, 10초 제한(기본값), 메뉴 이름·분류만 (매출·수량·매장 정보 없음)
    [call] = fake_gemini["calls"]
    assert call["url"].endswith(f"/models/{settings.GEMINI_MODEL}:generateContent")
    assert "key=" not in call["url"]
    assert call["headers"] == {"x-goog-api-key": FAKE_KEY}
    assert call["timeout"] == 10.0
    assert call["json"]["generationConfig"]["responseMimeType"] == "application/json"
    sent = json.loads(call["json"]["contents"][0]["parts"][0]["text"])
    assert sent == {
        "menus": [{"name": "아메리카노", "category": None}, {"name": "카페라떼", "category": None}],
        "pos_names": ["바닐라빈 라떼", "아이스 아메리카노"],
    }
    assert client.get(ALIASES_URL, headers=headers).json() == []  # AI 추천도 자동 저장 안 함


@pytest.mark.parametrize("reply", [
    httpx.ReadTimeout("timeout"),
    httpx.ConnectError("down"),
    500,
    403,
    "not json",
    json.dumps({"wrong": []}),
])
def test_gemini_failure_falls_back_to_similarity_without_logging_secrets(client, fake_gemini, caplog, reply):
    headers, ids = setup_store(client)
    fake_gemini["reply"] = reply
    with caplog.at_level(logging.DEBUG):
        result = suggest(client, headers, "아이스 아메리카노")

    assert result["아이스 아메리카노"]["method"] == "similarity"
    assert result["아이스 아메리카노"]["menu_id"] == ids["americano"]
    assert "유사도로 대체" in caplog.text
    # 키·프롬프트(보낸 메뉴 이름) 는 로그에 없음
    assert FAKE_KEY not in caplog.text
    assert "카페 POS" not in caplog.text and "pos_names" not in caplog.text


def test_suggest_validation(client, no_gemini):
    headers, _ = setup_store(client)
    assert client.post(SUGGEST_URL, json={"names": []}, headers=headers).status_code == 422
    assert client.post(SUGGEST_URL, json={"names": ["a"] * 51}, headers=headers).status_code == 422
