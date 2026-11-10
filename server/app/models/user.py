"""users 테이블 (ORM 모델 = DB 구조)."""
import enum
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.store import Store


class UserRole(str, enum.Enum):
    OWNER = "owner"   # 사장님 (모바일앱)
    ADMIN = "admin"   # 운영자 (관리자웹)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(50))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.OWNER)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # 사장님 1명 ↔ 매장 1개 (Store.owner 와 짝)
    store: Mapped[Optional["Store"]] = relationship(
        "Store", back_populates="owner", uselist=False
    )