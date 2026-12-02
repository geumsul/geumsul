from sqlalchemy import Boolean, Column, Enum, ForeignKey, Integer, Numeric, SmallInteger, String, text

from app.db.base import Base
from app.models.enums import ProductCategory, ProductUnit, enum_values


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)  # 어느 매장의 품목인지 (필수)
    # 어느 거래처에서 오는지. 거래처를 지우면 '거래처 미지정'(NULL)으로 (#65)
    supplier_id = Column(
        Integer,
        ForeignKey("suppliers.id", ondelete="SET NULL", name="fk_products_supplier_id_suppliers"),
        nullable=True,
    )

    name = Column(String, index=True, nullable=False)         # 품목명

    # 기본 단위: g / ml / ea(개). 재고·레시피 수량이 전부 이 단위 기준
    unit = Column(
        Enum(
            ProductUnit,
            name="product_unit",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
            length=10,
            validate_strings=True,
        ),
        nullable=True,
    )
    # 카테고리: 원두 / 유제품 / 시럽·소스 / 파우더 / 베이커리 / 일회용품 / 기타
    category = Column(
        Enum(
            ProductCategory,
            name="product_category",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
            length=20,
            validate_strings=True,
        ),
        nullable=True,
    )
    unit_price = Column(Integer, nullable=True)               # 단가 (원) — 묶음 1개 가격 (예: 원두 1kg 봉지 25000원)
    pack_size = Column(Numeric(12, 3), nullable=True)         # 묶음 단위 — 묶음 1개에 든 기본 단위 수량 (예: 1kg 봉지 → 1000 g)

    safety_stock = Column(Numeric(12, 3), default=0)          # 안전재고
    lead_time = Column(Integer, default=1)                    # 리드타임(발주 후 도착까지 걸리는 일수)
    # 발주주기(일) — 한 번 발주로 며칠을 버틸지. 추천 수량 계산 기간 = lead_time + order_cycle_days (#65)
    order_cycle_days = Column(SmallInteger, nullable=False, default=1, server_default=text("1"))
    expiration_date = Column(Integer, nullable=True)          # 유통기한(소비기한) - 일수 기준

    # false = 삭제된 품목 (논리 삭제, #41). 재고·판매·발주 이력이 이 품목을 가리키므로 행은 남긴다
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("true"))