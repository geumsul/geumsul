from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.base import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    # 어느 초안을 승인해서 만들어진 발주인지 (unique → 한 초안으로 발주가 두 번 생기지 않음)
    draft_id = Column(
        Integer, ForeignKey("order_drafts.id", ondelete="SET NULL"), unique=True, index=True, nullable=True
    )
    status = Column(String, default="ORDERED")  # ORDERED(발주완료), DELIVERED(입고완료)
    created_at = Column(DateTime(timezone=True), default=func.now())

    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Numeric(12, 3), nullable=False)  # 최종 확정된 발주 수량

    order = relationship("Order", back_populates="items")