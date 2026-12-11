"""POS 메뉴 이름(별칭) 연결 (#174).

- 판매 업로드: 메뉴명 정확히 일치 → 별칭 일치 순서 (sale_service 에서 active_alias_map 사용)
- 추천: GEMINI_API_KEY 가 있으면 Gemini, 없거나 실패한 이름은 글자 유사도(difflib)
- 저장: 사장님이 확인한 (이름 → 메뉴)만 저장. AI 추천은 자동 저장하지 않는다
"""
from difflib import SequenceMatcher

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.menu import Menu
from app.models.menu_alias import MenuAlias, alias_key
from app.services import gemini_client

METHOD_AI = "ai"
METHOD_SIMILARITY = "similarity"
SIMILARITY_CUTOFF = 0.4  # 이보다 낮으면 추천하지 않음


def _compact(name: str) -> str:
    """유사도 비교용: 소문자 + 공백 제거 ("아이스 아메리카노" → "아이스아메리카노")."""
    return "".join(alias_key(name).split())


def _similarity(a: str, b: str) -> float:
    a, b = _compact(a), _compact(b)
    if not a or not b:
        return 0.0
    ratio = SequenceMatcher(None, a, b).ratio()
    if a in b or b in a:  # "아메리카노" ⊂ "아이스아메리카노" 처럼 한쪽이 다른 쪽을 포함하면 가깝게 봄
        ratio = max(ratio, 0.8)
    return ratio


def _active_menus(db: Session, store_id: int) -> list[Menu]:
    return db.query(Menu).filter(Menu.store_id == store_id, Menu.is_active.is_(True)).order_by(Menu.id).all()


def _to_response(alias: MenuAlias, menu: Menu) -> dict:
    return {
        "id": alias.id,
        "alias": alias.alias,
        "menu_id": menu.id,
        "menu_name": menu.name,
        "created_at": alias.created_at,
    }


class MenuAliasService:
    @staticmethod
    def active_alias_map(db: Session, store_id: int) -> dict[str, Menu]:
        """{alias_key: 판매 중인 메뉴}. 판매 중지된 메뉴를 가리키는 별칭은 빠진다."""
        rows = (
            db.query(MenuAlias, Menu)
            .join(Menu, Menu.id == MenuAlias.menu_id)
            .filter(MenuAlias.store_id == store_id, Menu.store_id == store_id, Menu.is_active.is_(True))
            .all()
        )
        return {alias.alias_key: menu for alias, menu in rows}

    @staticmethod
    def list_aliases(db: Session, store_id: int, menu_id: int | None = None) -> list[dict]:
        query = (
            db.query(MenuAlias, Menu)
            .join(Menu, Menu.id == MenuAlias.menu_id)
            .filter(MenuAlias.store_id == store_id)
        )
        if menu_id is not None:
            query = query.filter(MenuAlias.menu_id == menu_id)
        return [_to_response(alias, menu) for alias, menu in query.order_by(Menu.id, MenuAlias.alias).all()]

    @staticmethod
    def save_aliases(db: Session, store_id: int, items: list[tuple[str, int]]) -> list[dict]:
        """사장님이 확인한 (별칭, 메뉴 id) 저장. 같은 별칭이 있으면 고른 메뉴로 바꾼다. 한 번에 commit."""
        menus = {m.id: m for m in _active_menus(db, store_id)}
        menu_names = {m.name for m in menus.values()}

        cleaned: dict[str, tuple[str, int]] = {}
        for raw_alias, menu_id in items:
            alias = raw_alias.strip()
            if menu_id not in menus:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"메뉴를 찾을 수 없습니다. (menu_id={menu_id})")
            if alias in menu_names:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"'{alias}'은(는) 이미 메뉴 이름이라 별칭으로 저장할 필요가 없습니다.",
                )
            key = alias_key(alias)
            if key in cleaned and cleaned[key][1] != menu_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"같은 이름 '{alias}'을(를) 서로 다른 메뉴에 연결했습니다.",
                )
            cleaned[key] = (alias, menu_id)

        existing = {
            a.alias_key: a
            for a in db.query(MenuAlias).filter(MenuAlias.store_id == store_id, MenuAlias.alias_key.in_(list(cleaned))).all()
        }
        saved: list[MenuAlias] = []
        for key, (alias, menu_id) in cleaned.items():
            row = existing.get(key)
            if row:
                row.alias, row.menu_id = alias, menu_id
            else:
                row = MenuAlias(store_id=store_id, menu_id=menu_id, alias=alias, alias_key=key)
                db.add(row)
            saved.append(row)
        db.commit()
        for row in saved:
            db.refresh(row)
        return [_to_response(row, menus[row.menu_id]) for row in saved]

    @staticmethod
    def delete_alias(db: Session, store_id: int, alias_id: int) -> None:
        row = db.query(MenuAlias).filter(MenuAlias.id == alias_id, MenuAlias.store_id == store_id).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="별칭을 찾을 수 없습니다.")
        db.delete(row)
        db.commit()

    @staticmethod
    def suggest(db: Session, store_id: int, names: list[str]) -> list[dict]:
        """미매칭 이름마다 추천 메뉴·이유·방식. 저장하지 않는다.

        1) GEMINI_API_KEY 가 있으면 Gemini (메뉴 이름만 보냄). 우리 메뉴 목록에 있는 답만 씀 → method=ai
        2) 키가 없거나, 실패했거나, Gemini 가 답하지 못한 이름 → 메뉴 이름·기존 별칭과 글자 유사도 → method=similarity
        """
        menus = _active_menus(db, store_id)
        by_name = {m.name: m for m in menus}
        unique_names = list(dict.fromkeys(n.strip() for n in names if n and n.strip()))

        ai = gemini_client.suggest_menus(unique_names, [{"name": m.name, "category": m.category} for m in menus]) or {}

        # 유사도 후보: 메뉴 이름 + 이미 저장한 별칭 (별칭과 비슷하면 그 별칭의 메뉴)
        candidates: list[tuple[str, Menu, bool]] = [(m.name, m, False) for m in menus]
        candidates += [(a["alias"], by_name[a["menu_name"]], True)
                       for a in MenuAliasService.list_aliases(db, store_id) if a["menu_name"] in by_name]

        results = []
        for name in unique_names:
            if name in ai:
                menu_name, reason = ai[name]
                menu = by_name[menu_name]
                results.append({"name": name, "menu_id": menu.id, "menu_name": menu.name,
                                "reason": reason, "method": METHOD_AI})
                continue

            best = max(candidates, key=lambda c: _similarity(name, c[0]), default=None)
            score = _similarity(name, best[0]) if best else 0.0
            if best and score >= SIMILARITY_CUTOFF:
                label, menu, is_alias = best
                where = f"기존 별칭 '{label}'" if is_alias else f"메뉴 '{label}'"
                results.append({"name": name, "menu_id": menu.id, "menu_name": menu.name,
                                "reason": f"{where}와(과) 이름이 비슷해요 (유사도 {round(score * 100)}%)",
                                "method": METHOD_SIMILARITY})
            else:
                results.append({"name": name, "menu_id": None, "menu_name": None,
                                "reason": "비슷한 메뉴 이름을 찾지 못했어요. 직접 골라주세요.",
                                "method": METHOD_SIMILARITY})
        return results
