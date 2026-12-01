"""sales 테이블 — 메뉴 판매 기록 (하루 · 메뉴 1개당 1행).

#29 부터 판매는 메뉴 기준(menu_id)으로 쌓는다.
예) 2026-11-30 아메리카노 42잔 189,000원 → (menu_id=아메리카노, sale_date=2026-11-30, quantity=42, revenue=189000)

product_id 는 카페 전환 전(품목 기준 CSV)에 쌓인 옛 데이터용으로만 남겨 둔다.
새 업로드는 product_id 를 채우지 않는다.
"""
from sqlalchemy import Column, Date, ForeignKey, Integer, Numeric

from app.db.base import Base


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)

    # 판매한 메뉴. 메뉴는 논리 삭제라 행이 남으므로 RESTRICT
    menu_id = Column(
        Integer,
        ForeignKey("menus.id", ondelete="RESTRICT", name="fk_sales_menu_id_menus"),
        index=True,
        nullable=True,
    )
    # 옛 품목 기준 판매 데이터용 (새 업로드는 NULL)
    product_id = Column(Integer, ForeignKey("products.id"), index=True, nullable=True)

    sale_date = Column(Date, index=True, nullable=False)  # 판매 일자
    quantity = Column(Numeric(12, 3), nullable=False)     # 판매 수량 (잔 수)
    revenue = Column(Integer, nullable=False)             # 매출액 (원)