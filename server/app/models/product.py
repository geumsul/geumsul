from sqlalchemy import Column, Integer, String
from app.db.base import Base  # 팀의 기본 Base 클래스 임포트

class Product(Base):
    __tablename__ = "products"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    category = Column(String)
    price = Column(Integer)
    current_stock = Column(Integer)