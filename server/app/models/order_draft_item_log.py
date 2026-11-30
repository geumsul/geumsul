"""발주 초안 수량 수정 이력 (AI 피드백 학습용 데이터).

사장님이 AI 추천 수량을 고칠 때마다 한 줄씩 쌓인다.
- suggested_quantity: AI 가 처음 추천한 수량
- before_quantity / after_quantity: 이번 수정 직전·직후 수량
→ "AI 가 몇 개를 추천했는데 사장님은 몇 개로 고쳤는가"를 학습에 쓸 수 있다.
"""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric
from sqlalchemy.sql import func

from app.db.base import Base


class OrderDraftItemLog(Base):
    __tablename__ = "order_draft_item_logs"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    draft_id = Column(Integer, ForeignKey("order_drafts.id", ondelete="CASCADE"), index=True, nullable=False)
    item_id = Column(Integer, ForeignKey("order_draft_items.id", ondelete="CASCADE"), index=True, nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), index=True, nullable=False)

    suggested_quantity = Column(Numeric(12, 3), nullable=False)  # AI 추천 수량 (수정 시점 기준)
    before_quantity = Column(Numeric(12, 3), nullable=False)     # 수정 전 수량 (처음 수정이면 = 추천 수량)
    after_quantity = Column(Numeric(12, 3), nullable=False)      # 수정 후 수량

    changed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # 수정한 사장님
    created_at = Column(DateTime(timezone=True), server_default=func.now())