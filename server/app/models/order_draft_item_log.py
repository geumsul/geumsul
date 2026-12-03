"""발주 초안 수량 수정 이력 (AI 피드백 학습용 데이터).

사장님이 AI 추천 수량을 고칠 때마다 한 줄씩 쌓인다.
- suggested_quantity: AI 가 처음 추천한 수량
- before_quantity / after_quantity: 이번 수정 직전·직후 수량
→ "AI 가 몇 개를 추천했는데 사장님은 몇 개로 고쳤는가"를 학습에 쓸 수 있다.

change_type (#78)
- OWNER_EDIT: 사장님 수정 (학습 데이터)
- REGENERATE_RESET: 초안 재생성 때 추천 수량이 바뀌어 서버가 사장님 수정값을 초기화한 기록
  (before = 초기화된 수정값, after = 새 추천 수량, changed_by = NULL). 학습할 때는 빼야 한다.
"""
from sqlalchemy import Column, DateTime, Enum, ForeignKey, Integer, Numeric
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.enums import DraftItemLogChangeType, enum_values


class OrderDraftItemLog(Base):
    __tablename__ = "order_draft_item_logs"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False)
    draft_id = Column(Integer, ForeignKey("order_drafts.id", ondelete="CASCADE"), index=True, nullable=False)
    # 초안을 다시 만들 때(#65 generate) 더 이상 부족하지 않은 품목은 초안에서 빠진다.
    # 그래도 사장님 수정 이력(학습 데이터)은 남겨야 하므로 CASCADE 가 아니라 SET NULL.
    # (draft_id, product_id 로 어떤 초안·품목의 이력인지 계속 알 수 있다)
    item_id = Column(
        Integer,
        ForeignKey("order_draft_items.id", ondelete="SET NULL", name="fk_order_draft_item_logs_item_id"),
        index=True,
        nullable=True,
    )
    product_id = Column(Integer, ForeignKey("products.id"), index=True, nullable=False)

    suggested_quantity = Column(Numeric(12, 3), nullable=False)  # AI 추천 수량 (수정 시점 기준)
    before_quantity = Column(Numeric(12, 3), nullable=False)     # 수정 전 수량 (처음 수정이면 = 추천 수량)
    after_quantity = Column(Numeric(12, 3), nullable=False)      # 수정 후 수량

    changed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # 수정한 사장님
    change_type = Column(
        Enum(
            DraftItemLogChangeType,
            name="draft_item_log_change_type",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
            length=20,
            validate_strings=True,
        ),
        nullable=False,
        default=DraftItemLogChangeType.OWNER_EDIT,
        server_default=DraftItemLogChangeType.OWNER_EDIT.value,
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
