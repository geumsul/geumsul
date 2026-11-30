from sqlalchemy import Column, Integer, Numeric, String, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.base import Base

class OrderDraft(Base):
    __tablename__ = "order_drafts"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    status = Column(String, default="PENDING")  # PENDING(대기), APPROVED(승인됨), REJECTED(거절됨)
    created_at = Column(DateTime(timezone=True), default=func.now())
    
    # 1:N 관계 설정 (초안 하나에 여러 아이템이 들어감)
    items = relationship("OrderDraftItem", back_populates="draft", cascade="all, delete-orphan")

class OrderDraftItem(Base):
    __tablename__ = "order_draft_items"

    id = Column(Integer, primary_key=True, index=True)
    draft_id = Column(Integer, ForeignKey("order_drafts.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    
    suggested_quantity = Column(Numeric(12, 3), nullable=False)  # 승범님이 만든 AI가 추천한 수량
    adjusted_quantity = Column(Numeric(12, 3), nullable=True)    # 사장님이 수정한 수량 (수정 안했으면 None)
    predict_reason = Column(String, nullable=True)             # AI 예측 근거 (예: "내일 비 예보로 파전 수요 증가 예상")

    draft = relationship("OrderDraft", back_populates="items")