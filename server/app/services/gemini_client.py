"""Gemini 로 POS 메뉴 이름 → 우리 메뉴 추천 (#174). 새 패키지 없이 httpx 로 REST 호출.

보내는 것: POS 메뉴 이름 + 우리 메뉴 이름·분류 (매출·수량·매장·개인정보는 보내지 않음)
받는 것: JSON {"results": [{"pos_name", "menu", "reason"}]}. 우리 메뉴 목록에 없는 menu 는 버린다.

키가 없거나, 호출 실패·타임아웃·형식 오류면 None → 호출한 쪽이 글자 유사도로 대체한다.
키와 프롬프트 내용은 로그에 남기지 않는다 (실패 종류만 남김). 키는 URL 이 아니라 헤더로 보낸다
(httpx 가 요청 URL 을 로그에 남길 수 있어서 ?key= 를 쓰지 않음).
"""
import json
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_NAMES = 50

SYSTEM_PROMPT = (
    "너는 카페 POS에 찍힌 메뉴 이름을 매장의 메뉴 목록 중 하나에 연결하는 도우미다. "
    "매장 메뉴는 분류 단위일 수 있다 (예: '아이스 아메리카노' → '에스프레소 음료'). "
    "pos_names 의 각 이름마다 menus 중 가장 알맞은 메뉴의 name 을 글자 그대로 menu 에 넣어라. "
    "알맞은 메뉴가 없으면 menu 는 null 이다. reason 은 한국어 한 문장(40자 이내)으로 왜 그 메뉴인지 쓴다. "
    "menus 에 없는 이름을 만들어내지 마라. JSON 만 답한다."
)

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pos_name": {"type": "string"},
                    "menu": {"type": ["string", "null"]},
                    "reason": {"type": "string"},
                },
                "required": ["pos_name", "menu", "reason"],
            },
        }
    },
    "required": ["results"],
}


def suggest_menus(pos_names: list[str], menus: list[dict]) -> dict[str, tuple[str, str]] | None:
    """{POS 이름: (우리 메뉴 이름, 이유)}. 키가 없거나 실패하면 None.

    menus: [{"name": "에스프레소 음료", "category": "음료"}, ...] (이름·분류만)
    반환에는 우리 메뉴 목록에 있는 메뉴로 답한 이름만 들어 있다 (나머지는 호출한 쪽에서 유사도로 대체).
    """
    if not settings.GEMINI_API_KEY or not pos_names or not menus:
        return None

    names = pos_names[:MAX_NAMES]
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{
            "role": "user",
            "parts": [{"text": json.dumps({"menus": menus, "pos_names": names}, ensure_ascii=False)}],
        }],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": RESPONSE_SCHEMA,
        },
    }
    try:
        res = httpx.post(
            API_URL.format(model=settings.GEMINI_MODEL),
            json=payload,
            headers={"x-goog-api-key": settings.GEMINI_API_KEY},
            timeout=settings.GEMINI_TIMEOUT,
        )
        res.raise_for_status()
        text = res.json()["candidates"][0]["content"]["parts"][0]["text"]
        results = json.loads(text)["results"]
    except httpx.TimeoutException:
        logger.warning("Gemini 메뉴 추천 시간 초과 → 유사도로 대체")
        return None
    except httpx.HTTPStatusError as e:
        logger.warning("Gemini 메뉴 추천 실패 (HTTP %s) → 유사도로 대체", e.response.status_code)
        return None
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
        logger.warning("Gemini 메뉴 추천 실패 (%s) → 유사도로 대체", type(e).__name__)
        return None

    menu_names = {m["name"] for m in menus}
    asked = set(names)
    picked: dict[str, tuple[str, str]] = {}
    for item in results if isinstance(results, list) else []:
        if not isinstance(item, dict):
            continue
        pos_name, menu, reason = item.get("pos_name"), item.get("menu"), item.get("reason")
        # 물어본 이름이 아니거나, 우리 메뉴 목록에 없는 답은 버린다
        if pos_name in asked and isinstance(menu, str) and menu in menu_names:
            picked[pos_name] = (menu, str(reason or "").strip()[:200] or "AI가 비슷한 메뉴로 판단했어요.")
    return picked
