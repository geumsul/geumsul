"""menus / menu_recipes 테이블 — 카페 메뉴와 메뉴 1개를 만드는 데 드는 재료(레시피).

예) 아메리카노 1잔 = 원두 18g + 컵 1개
    menus:        (id=1, name="아메리카노", category="커피", price=4500)
    menu_recipes: (menu_id=1, product_id=원두, quantity=18)
                  (menu_id=1, product_id=컵,   quantity=1)

레시피 수량은 품목(products)의 단위(g, ml, 개) 기준이다.
"""
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.product import Product


class Menu(Base):
    __tablename__ = "menus"
    __table_args__ = (
        # 같은 매장 안에서 "판매 중인" 메뉴 이름은 겹치면 안 된다.
        # 삭제(is_active=false)한 메뉴와는 이름이 같아도 된다 → 부분 유니크 인덱스
        Index(
            "uq_menus_store_id_name_active",
            "store_id",
            "name",
            unique=True,
            postgresql_where=text("is_active"),
            sqlite_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)           # 메뉴명 (POS 의 메뉴 이름과 같게)
    category: Mapped[Optional[str]] = mapped_column(String(50))              # 분류 (예: 커피 / 논커피 / 디저트), 자유 입력
    price: Mapped[Optional[int]] = mapped_column(Integer)                    # 판매가 (원)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    recipe: Mapped[list["MenuRecipe"]] = relationship(
        back_populates="menu", cascade="all, delete-orphan", order_by="MenuRecipe.id"
    )


class MenuRecipe(Base):
    __tablename__ = "menu_recipes"
    __table_args__ = (
        UniqueConstraint("menu_id", "product_id", name="uq_menu_recipes_menu_id_product_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    menu_id: Mapped[int] = mapped_column(
        ForeignKey("menus.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # 레시피에 쓰이는 품목은 함부로 지워지지 않게 RESTRICT
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)  # 메뉴 1개당 사용량

    menu: Mapped["Menu"] = relationship(back_populates="recipe")
    product: Mapped["Product"] = relationship()

    # 응답 스키마에서 바로 쓰도록 (from_attributes)
    @property
    def product_name(self) -> str:
        return self.product.name

    @property
    def unit(self) -> Optional[str]:
        return self.product.unit