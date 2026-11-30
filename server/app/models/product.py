from sqlalchemy import Column, Integer, Numeric, String, ForeignKey
from app.db.base import Base

class Product(Base):
    __tablename__ = "products"
    
    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)  # 어느 매장의 품목인지 (필수)
    supplier_id = Column(Integer, nullable=True)              # 어느 거래처에서 오는지
    
    name = Column(String, index=True, nullable=False)         # 품목명
    unit = Column(String, nullable=True)                      # 단위 (예: kg, box, ea)
    safety_stock = Column(Numeric(12, 3), default=0)          # 안전재고
    lead_time = Column(Integer, default=1)                    # 리드타임(발주 후 도착까지 걸리는 일수)
    expiration_date = Column(Integer, nullable=True)          # 유통기한(소비기한) - 일수 기준