"""stores 테이블 (ORM 모델 = DB 구조)."""
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    business_type: Mapped[Optional[str]] = mapped_column(String(50))     # 업종 (예: 한식, 카페)
    address: Mapped[Optional[str]] = mapped_column(String(255))
    operating_days: Mapped[Optional[str]] = mapped_column(String(50))    # 영업요일 (예: "MON,TUE,WED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # 사장님(User)과 1:1 — unique=True 로 한 사장님이 매장을 2개 만들 수 없게 DB 레벨에서 막는다
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    owner: Mapped["User"] = relationship("User", back_populates="store")