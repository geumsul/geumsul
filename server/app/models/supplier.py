from sqlalchemy import Column, ForeignKey, Integer, Numeric, String

from app.db.base import Base


class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    # 어느 매장의 거래처인지 (매장마다 거래처를 따로 관리)
    store_id = Column(
        Integer, ForeignKey("stores.id", ondelete="CASCADE"), index=True, nullable=False
    )

    name = Column(String, index=True, nullable=False)         # 거래처명
    contact_info = Column(String, nullable=True)              # 연락처
    order_deadline = Column(String, nullable=True)            # 발주 마감시간 (예: "14:00")
    min_order_quantity = Column(Numeric(12, 3), default=1)    # 최소 주문 수량