from sqlalchemy import Column, Integer, String
from app.db.base import Base

class Supplier(Base):
    __tablename__ = "suppliers"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False)         # 거래처명
    contact_info = Column(String, nullable=True)              # 연락처
    order_deadline = Column(String, nullable=True)            # 발주 마감시간 (예: "14:00")
    min_order_quantity = Column(Integer, default=1)           # 최소 주문 수량