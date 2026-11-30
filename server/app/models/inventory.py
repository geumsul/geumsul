from sqlalchemy import Column, Integer, Numeric, String, ForeignKey, DateTime
from sqlalchemy.sql import func
from app.db.base import Base

# 현재 재고 테이블
class Inventory(Base):
    __tablename__ = "inventory"
    
    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), index=True, nullable=False)
    quantity = Column(Numeric(12, 3), default=0, nullable=False)          # 현재 남은 수량
    last_updated = Column(DateTime(timezone=True), onupdate=func.now(), default=func.now())

# 재고 변동 이력(로그) 테이블
class InventoryLog(Base):
    __tablename__ = "inventory_logs"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), index=True, nullable=False)
    change_type = Column(String, nullable=False)        # 변동 사유 ("RECEIVE":입고, "ADJUST":조정, "DISCARD":폐기 등)
    amount = Column(Numeric(12, 3), nullable=False)          # 변동량 (+/-)
    after_quantity = Column(Numeric(12, 3), nullable=False)  # 변동 후 남은 수량
    created_at = Column(DateTime(timezone=True), default=func.now())
    notes = Column(String, nullable=True)               # 상세 메모