from sqlalchemy import Column, Integer, Numeric, ForeignKey, Date
from app.db.base import Base

class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), index=True, nullable=False)
    
    sale_date = Column(Date, index=True, nullable=False) # 판매 일자
    quantity = Column(Numeric(12, 3), nullable=False)    # 판매 수량
    revenue = Column(Integer, nullable=False)            # 해당 품목 매출액