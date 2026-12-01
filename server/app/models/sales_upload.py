"""sales_uploads 테이블 — 판매 CSV 업로드 이력 (#54).

업로드 1번 = 1행. 잘못된 줄이 있어 저장하지 않은 업로드(saved=false)도 기록한다.
(헤더가 틀리거나 재고가 부족해서 400 으로 끝난 요청은 기록하지 않는다)
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SalesUpload(Base):
    __tablename__ = "sales_uploads"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)    # 올린 파일 이름
    saved: Mapped[bool] = mapped_column(Boolean, nullable=False)           # false = 잘못된 줄이 있어 저장 안 함
    total: Mapped[int] = mapped_column(Integer, nullable=False)            # 데이터 줄 수 (빈 줄 제외)
    success: Mapped[int] = mapped_column(Integer, nullable=False)          # 저장된 줄 수
    failed: Mapped[int] = mapped_column(Integer, nullable=False)           # 잘못된 줄 수
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )