from sqlalchemy import Column, Integer, String
from app.db.base import Base

class Store(Base):
    __tablename__ = "stores"
    
    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, index=True, nullable=True) # 나중에 User 테이블과 연결
    name = Column(String, index=True, nullable=False)     # 매장명
    business_type = Column(String, nullable=True)         # 업종
    address = Column(String, nullable=True)               # 주소
    operating_days = Column(String, nullable=True)        # 영업요일 (예: "월,화,수,목,금")