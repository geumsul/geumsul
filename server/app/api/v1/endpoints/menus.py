"""메뉴·레시피 API — 로그인한 사장님 매장의 메뉴만 다룬다."""
from typing import List, Optional

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentStore, DbSession
from app.schemas.menu import MenuCreate, MenuResponse, MenuUpdate
from app.services.menu_service import MenuService

router = APIRouter()


@router.get("/", response_model=List[MenuResponse])
def get_menus(
    store: CurrentStore,
    db: DbSession,
    include_inactive: bool = Query(default=False, description="true 면 삭제한 메뉴도 포함"),
    category: Optional[str] = Query(default=None, description="분류로 거르기 (예: 커피)"),
):
    """메뉴 목록 (레시피 포함). 메뉴가 없으면 빈 목록 []."""
    return MenuService.get_menus(db, store.id, include_inactive, category)


@router.post("/", response_model=MenuResponse, status_code=status.HTTP_201_CREATED)
def create_menu(data: MenuCreate, store: CurrentStore, db: DbSession):
    """메뉴 등록. recipe 에 재료(내 매장 품목)와 1잔당 사용량을 함께 보낼 수 있다."""
    return MenuService.create_menu(db, store.id, data)


@router.get("/{menu_id}", response_model=MenuResponse)
def get_menu(menu_id: int, store: CurrentStore, db: DbSession):
    """메뉴 상세 (삭제한 메뉴도 조회 가능, is_active 로 구분)."""
    return MenuService.get_menu(db, store.id, menu_id)


@router.put("/{menu_id}", response_model=MenuResponse)
def update_menu(menu_id: int, data: MenuUpdate, store: CurrentStore, db: DbSession):
    """메뉴 수정. 보낸 필드만 바뀌고, recipe 를 보내면 레시피 전체가 교체된다."""
    return MenuService.update_menu(db, store.id, menu_id, data)


@router.delete("/{menu_id}")
def delete_menu(menu_id: int, store: CurrentStore, db: DbSession):
    """메뉴 삭제 (is_active=false, 과거 판매 기록 보존)."""
    MenuService.delete_menu(db, store.id, menu_id)
    return {"message": "메뉴가 삭제되었습니다."}