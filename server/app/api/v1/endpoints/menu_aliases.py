"""POS 메뉴 이름(별칭) 연결 API (#174) — 로그인한 사장님 매장의 별칭만 다룬다.

흐름: 판매 업로드 응답 unmatched → POST /suggest 로 추천 → 사장님이 확인/다른 메뉴 선택
      → POST / 로 별칭 저장 → 같은 파일을 다시 업로드하면 별칭으로 매칭된다.
AI 추천은 저장하지 않는다 (반드시 POST / 로 사장님이 확인한 것만 저장).
"""
from typing import List, Optional

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentStore, DbSession
from app.schemas.menu_alias import MenuAliasCreate, MenuAliasResponse, MenuSuggestRequest, MenuSuggestResponse
from app.services.menu_alias_service import MenuAliasService

router = APIRouter()


@router.get("/", response_model=List[MenuAliasResponse])
def list_menu_aliases(
    store: CurrentStore,
    db: DbSession,
    menu_id: Optional[int] = Query(default=None, description="이 메뉴의 별칭만"),
):
    """별칭 목록 (메뉴 순). 판매 중지된 메뉴의 별칭도 포함 (업로드 매칭에는 안 쓰임)."""
    return MenuAliasService.list_aliases(db, store.id, menu_id)


@router.post("/", response_model=List[MenuAliasResponse], status_code=status.HTTP_201_CREATED)
def save_menu_aliases(data: MenuAliasCreate, store: CurrentStore, db: DbSession):
    """사장님이 확인한 (POS 이름 → 메뉴) 저장 → 그 파일을 다시 업로드하면 별칭으로 매칭된다.

    - 같은 별칭(앞뒤 공백·대소문자 무시)이 있으면 고른 메뉴로 바뀐다
    - 판매 중이 아닌 메뉴·다른 매장 메뉴면 404, 메뉴 이름과 똑같은 별칭이면 400
    - 같은 요청에서 한 이름을 서로 다른 메뉴에 연결하면 400
    """
    return MenuAliasService.save_aliases(db, store.id, [(i.alias, i.menu_id) for i in data.items])


@router.delete("/{alias_id}")
def delete_menu_alias(alias_id: int, store: CurrentStore, db: DbSession):
    """별칭 삭제. 다른 매장 별칭이면 404."""
    MenuAliasService.delete_alias(db, store.id, alias_id)
    return {"message": "별칭이 삭제되었습니다."}


@router.post("/suggest", response_model=MenuSuggestResponse)
def suggest_menus(data: MenuSuggestRequest, store: CurrentStore, db: DbSession):
    """미매칭 POS 이름마다 추천 메뉴·이유·방식(ai / similarity). **저장하지 않음**.

    - GEMINI_API_KEY 가 있으면 Gemini (POS 이름 + 내 메뉴 이름·분류만 보냄, 매출·수량은 안 보냄)
    - 키가 없거나 실패·시간 초과(GEMINI_TIMEOUT, 기본 10초)·목록에 없는 답이면 글자 유사도(메뉴 이름 + 기존 별칭)
    - 비슷한 게 없으면 menu_id=null
    """
    return {"suggestions": MenuAliasService.suggest(db, store.id, data.names)}
