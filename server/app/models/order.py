from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.base import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    # 어느 초안을 승인해서 만들어진 발주인지.
    # #65부터 승인 시 거래처별로 발주를 나누므로 초안 1개 → 발주 여러 건 (unique 아님).
    # 중복 승인은 초안 상태(PENDING → APPROVED)로 막는다.
    draft_id = Column(
        Integer, ForeignKey("order_drafts.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # 발주 시점의 거래처 (#80). 나중에 품목의 거래처가 바뀌어도 과거 발주 표시는 그대로.
    # 거래처를 삭제하면 id 는 NULL 이 되지만 이름(supplier_name)은 남는다.
    # #65 이전 발주 중 거래처가 섞여 있던 발주는 둘 다 NULL.
    supplier_id = Column(
        Integer,
        ForeignKey("suppliers.id", ondelete="SET NULL", name="fk_orders_supplier_id_suppliers"),
        index=True,
        nullable=True,
    )
    supplier_name = Column(String, nullable=True)  # 발주 시점 거래처명 스냅샷
    status = Column(String, default="ORDERED")  # ORDERED(발주완료), DELIVERED(입고완료)
    created_at = Column(DateTime(timezone=True), default=func.now())

    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Numeric(12, 3), nullable=False)  # 최종 확정된 발주 수량
    # 발주 시점의 품목 리드타임(일) 스냅샷 (#121). 입고 예정일 = 발주일 + 이 값.
    # 나중에 품목 리드타임을 바꿔도 과거 발주의 예정일은 그대로. #121 이전 발주는 NULL → 품목의 현재 리드타임 사용
    lead_time = Column(Integer, nullable=True)

    order = relationship("Order", back_populates="items")