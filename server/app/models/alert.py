from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.db.base import Base

class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    alert_type = Column(String, nullable=False)  # 알림 종류 (예: "LOW_STOCK", "SALES_SPIKE", "NEW_DRAFT")
    message = Column(String, nullable=False)     # 알림 내용
    is_read = Column(Boolean, default=False)     # 읽음 여부 (처음엔 무조건 안 읽음 상태)
    created_at = Column(DateTime(timezone=True), default=func.now())