from fastapi import HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.models.menu import Menu, MenuRecipe
from app.models.product import Product
from app.schemas.menu import MenuCreate, MenuUpdate, RecipeItemIn


class MenuService:
    @staticmethod
    def _query(db: Session, store_id: int):
        return (
            db.query(Menu)
            .options(selectinload(Menu.recipe).selectinload(MenuRecipe.product))
            .filter(Menu.store_id == store_id)
        )

    @staticmethod
    def _ensure_name_available(db: Session, store_id: int, name: str, exclude_id: int | None = None) -> None:
        query = db.query(Menu.id).filter(
            Menu.store_id == store_id, Menu.name == name, Menu.is_active.is_(True)
        )
        if exclude_id is not None:
            query = query.filter(Menu.id != exclude_id)
        if query.first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="같은 이름의 메뉴가 이미 있습니다.")

    @staticmethod
    def _build_recipe(db: Session, store_id: int, items: list[RecipeItemIn]) -> list[MenuRecipe]:
        """레시피 품목이 전부 내 매장 품목인지 확인하고 MenuRecipe 목록을 만든다."""
        if not items:
            return []
        ids = {i.product_id for i in items}
        my_ids = {
            pid
            for (pid,) in db.query(Product.id)
            .filter(Product.store_id == store_id, Product.id.in_(ids), Product.is_active.is_(True))  # 삭제된 품목 X (#41)
            .all()        }
        missing = sorted(ids - my_ids)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"내 매장에 등록된 품목이 아닙니다. (product_id={', '.join(map(str, missing))})",
            )
        return [MenuRecipe(product_id=i.product_id, quantity=i.quantity) for i in items]

    @staticmethod
    def get_menus(
        db: Session, store_id: int, include_inactive: bool = False, category: str | None = None
    ) -> list[Menu]:
        query = MenuService._query(db, store_id)
        if not include_inactive:
            query = query.filter(Menu.is_active.is_(True))
        if category:
            query = query.filter(Menu.category == category.strip())
        return query.order_by(Menu.id).all()

    @staticmethod
    def get_menu(db: Session, store_id: int, menu_id: int, active_only: bool = False) -> Menu:
        # 다른 매장의 메뉴는 "없는 것"으로 취급 → 404
        query = MenuService._query(db, store_id).filter(Menu.id == menu_id)
        if active_only:
            query = query.filter(Menu.is_active.is_(True))
        menu = query.first()
        if not menu:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="메뉴를 찾을 수 없습니다.")
        return menu

    @staticmethod
    def create_menu(db: Session, store_id: int, data: MenuCreate) -> Menu:
        MenuService._ensure_name_available(db, store_id, data.name)
        menu = Menu(store_id=store_id, name=data.name, category=data.category, price=data.price, is_active=True)
        menu.recipe = MenuService._build_recipe(db, store_id, data.recipe)
        db.add(menu)
        db.commit()
        return MenuService.get_menu(db, store_id, menu.id)

    @staticmethod
    def update_menu(db: Session, store_id: int, menu_id: int, data: MenuUpdate) -> Menu:
        menu = MenuService.get_menu(db, store_id, menu_id, active_only=True)
        update = data.model_dump(exclude_unset=True, exclude={"recipe"})

        if "name" in update and update["name"] is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="메뉴명은 비울 수 없습니다.")
        if update.get("name") and update["name"] != menu.name:
            MenuService._ensure_name_available(db, store_id, update["name"], exclude_id=menu.id)

        for key, value in update.items():
            setattr(menu, key, value)

        # recipe 를 보냈을 때만 전체 교체 (안 보내면 기존 레시피 유지)
        if data.recipe is not None:
            new_recipe = MenuService._build_recipe(db, store_id, data.recipe)
            menu.recipe.clear()
            db.flush()  # 기존 행을 먼저 지워야 (menu_id, product_id) 유니크 제약에 안 걸림
            menu.recipe.extend(new_recipe)

        db.commit()
        db.expire_all()
        return MenuService.get_menu(db, store_id, menu.id)

    @staticmethod
    def delete_menu(db: Session, store_id: int, menu_id: int) -> None:
        """논리 삭제 (is_active=false). 과거 판매 기록이 이 메뉴를 가리킬 수 있어서 행은 남긴다."""
        menu = MenuService.get_menu(db, store_id, menu_id, active_only=True)
        menu.is_active = False
        db.commit()

    @staticmethod
    def is_product_used_in_recipe(db: Session, product_id: int) -> bool:
        return db.query(MenuRecipe.id).filter(MenuRecipe.product_id == product_id).first() is not None