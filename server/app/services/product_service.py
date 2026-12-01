from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.enums import ProductCategory
from app.models.menu import Menu, MenuRecipe
from app.models.product import Product
from app.models.supplier import Supplier
from app.schemas.product import ProductCreate, ProductUpdate


class ProductService:
    @staticmethod
    def _validate_supplier(db: Session, store_id: int, supplier_id: int | None) -> None:
        """거래처를 지정했다면 내 매장의 거래처인지 확인한다. (None 은 '거래처 미지정'이라 통과)"""
        if supplier_id is None:
            return
        exists = (
            db.query(Supplier.id)
            .filter(Supplier.id == supplier_id, Supplier.store_id == store_id)
            .first()
        )
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="내 매장에 등록된 거래처가 아닙니다.",
            )

    @staticmethod
    def create_product(db: Session, store_id: int, data: ProductCreate) -> Product:
        ProductService._validate_supplier(db, store_id, data.supplier_id)
        product = Product(**data.model_dump(), store_id=store_id)
        db.add(product)
        db.commit()
        db.refresh(product)
        return product

    @staticmethod
    def get_products(
        db: Session,
        store_id: int,
        category: ProductCategory | None = None,
        include_inactive: bool = False,
    ) -> list[Product]:
        query = db.query(Product).filter(Product.store_id == store_id)
        if not include_inactive:
            query = query.filter(Product.is_active.is_(True))
        if category is not None:
            query = query.filter(Product.category == category)
        return query.order_by(Product.id).all()

    @staticmethod
    def get_product(db: Session, store_id: int, product_id: int) -> Product:
        # 다른 매장의 품목, 삭제된(is_active=false) 품목은 "없는 것"으로 취급 → 404
        product = (
            db.query(Product)
            .filter(Product.id == product_id, Product.store_id == store_id, Product.is_active.is_(True))
            .first()
        )
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="품목을 찾을 수 없습니다.")
        return product

    @staticmethod
    def update_product(db: Session, store_id: int, product_id: int, data: ProductUpdate) -> Product:
        product = ProductService.get_product(db, store_id, product_id)
        update_data = data.model_dump(exclude_unset=True)

        # supplier_id 를 보냈을 때만 검사 (null 을 보내면 거래처 해제)
        if "supplier_id" in update_data:
            ProductService._validate_supplier(db, store_id, update_data["supplier_id"])

        for key, value in update_data.items():
            setattr(product, key, value)
        db.commit()
        db.refresh(product)
        return product

    @staticmethod
    def delete_product(db: Session, store_id: int, product_id: int) -> None:
        """논리 삭제 (is_active=false, #41).

        재고·재고 이력·판매·발주가 이 품목을 FK 로 가리키므로 행을 지우지 않는다.
        (물리 삭제하면 Postgres 에서 FK 위반 → 500)
        """
        product = ProductService.get_product(db, store_id, product_id)

        # 판매 중인 메뉴의 레시피에 쓰이는 품목은 지울 수 없다 (판매 업로드 때 재고 차감이 꼬임)
        used = (
            db.query(MenuRecipe.id)
            .join(Menu, MenuRecipe.menu_id == Menu.id)
            .filter(MenuRecipe.product_id == product.id, Menu.is_active.is_(True))
            .first()
        )
        if used:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="메뉴 레시피에서 사용 중인 품목입니다. 레시피에서 먼저 빼주세요.",
            )

        product.is_active = False
        db.commit()