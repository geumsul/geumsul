from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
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

    suggested_quantity = Column(Numeric(12, 3), nullable=False)  # 추천 수량 (부족분을 묶음 단위로 올림)
    adjusted_quantity = Column(Numeric(12, 3), nullable=True)    # 사장님이 수정한 수량 (수정 안했으면 None)

    # ---- 계산 근거 (#65). 추천 수량 = 묶음 올림(max(0, forecast_qty + safety_stock - current_stock - incoming_qty))
    forecast_qty = Column(Numeric(12, 3), nullable=True)    # 기간(리드타임 + 발주주기) 내 예측 재료 수요
    current_stock = Column(Numeric(12, 3), nullable=True)   # 초안 만들 때 현재 재고
    incoming_qty = Column(Numeric(12, 3), nullable=True)    # 입고 예정 (ORDERED 발주 수량 합)
    safety_stock = Column(Numeric(12, 3), nullable=True)    # 초안 만들 때 안전재고

    # 예측 근거 (predict_reason 문자열을 대체):
    # {"factors": [{"feature": "...", "label": "...", "effect": 12.3}], "cold_start": false}
    explanation = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)

    draft = relationship("OrderDraft", back_populates="items")