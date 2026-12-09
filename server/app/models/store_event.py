"""store_events 테이블 — 사장님이 미리 입력하는 매장 일정 (#141).

판매 기록만으로는 알 수 없는 일정을 발주 초안 계산에 반영한다.
- GROUP_ORDER(단체 주문): 그 날짜 + 메뉴 분류 → 예측에 +quantity (메뉴 개수)
- EVENT(행사):           그 날짜 + 메뉴 분류 → 예측 × multiplier
- CLOSED(휴무):          그 날짜 매장 전체 → 예측 0 (category·quantity·multiplier 없음)

category 는 menus.category 와 같은 값(예: "커피")이다.
"""
from sqlalchemy import Column, Date, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.enums import StoreEventType, enum_values


class StoreEvent(Base):
    __tablename__ = "store_events"
    __table_args__ = (
        # 초안 생성 때 "이 매장의 기간 내 일정"을 조회한다
        Index("ix_store_events_store_id_event_date", "store_id", "event_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    event_date = Column(Date, nullable=False)  # 일정 날짜 (한국 시간 기준 날짜)
    event_type = Column(
        Enum(
            StoreEventType,
            name="store_event_type",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
            length=20,
            validate_strings=True,
        ),
        nullable=False,
    )
    category = Column(String(50), nullable=True)           # 메뉴 분류 (휴무는 NULL)
    quantity = Column(Numeric(12, 3), nullable=True)       # 단체 주문 수량 (메뉴 개수)
    multiplier = Column(Numeric(6, 3), nullable=True)      # 행사 배율 (예: 1.5)
    memo = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)