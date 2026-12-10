"""POS 메뉴 이름(별칭) 연결 API 스키마 (#174)."""
from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

from app.models.menu_alias import ALIAS_MAX_LENGTH

AliasText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=ALIAS_MAX_LENGTH)]


class MenuAliasResponse(BaseModel):
    id: int
    alias: str          # POS 메뉴 이름 (사장님이 확인한 그대로)
    menu_id: int
    menu_name: str
    created_at: datetime


class MenuAliasItem(BaseModel):
    alias: AliasText    # POS 메뉴 이름 (앞뒤 공백 제거)
    menu_id: int        # 연결할 내 매장 메뉴 (판매 중)


class MenuAliasCreate(BaseModel):
    """사장님이 확인한 연결. 같은 별칭(대소문자·앞뒤 공백 무시)이 이미 있으면 고른 메뉴로 바뀐다."""
    items: List[MenuAliasItem] = Field(min_length=1, max_length=100)


class MenuSuggestRequest(BaseModel):
    names: List[AliasText] = Field(min_length=1, max_length=50)  # 판매 업로드의 unmatched 이름들


class MenuSuggestion(BaseModel):
    name: str                       # 미매칭 POS 메뉴 이름
    menu_id: Optional[int] = None   # 추천 메뉴 (못 찾으면 null)
    menu_name: Optional[str] = None
    reason: str                     # 추천 이유 (화면에 그대로 표시)
    method: Literal["ai", "similarity"]  # ai = Gemini, similarity = 글자 유사도


class MenuSuggestResponse(BaseModel):
    suggestions: List[MenuSuggestion]
