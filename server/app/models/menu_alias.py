"""menu_aliases 테이블 — POS 메뉴 이름(별칭) → 오더핏 메뉴 연결 (#174).

오더핏 메뉴는 분류 단위(예: "에스프레소 음료")인데 POS 에는 실제 메뉴 이름(예: "아이스 아메리카노")이 찍힌다.
사장님이 확인한 연결만 저장한다 (AI 추천은 자동 저장하지 않음).

예) menus:        (id=3, name="에스프레소 음료")
    menu_aliases: (store_id=1, alias="아이스 아메리카노", alias_key="아이스 아메리카노", menu_id=3)

- alias: 사장님이 본 이름 그대로 (앞뒤 공백만 제거)
- alias_key: 비교용 (앞뒤 공백 제거 + 소문자) → 매장별 유니크. "Americano " 와 "americano" 는 같은 별칭
- 메뉴가 판매 중지(is_active=false)되면 그 별칭은 업로드 매칭에 쓰지 않는다
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ALIAS_MAX_LENGTH = 100


def alias_key(name: str) -> str:
    """별칭 비교용 키: 앞뒤 공백 제거 + 대소문자 무시."""
    return name.strip().casefold()


class MenuAlias(Base):
    __tablename__ = "menu_aliases"
    __table_args__ = (
        UniqueConstraint("store_id", "alias_key", name="uq_menu_aliases_store_id_alias_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    menu_id: Mapped[int] = mapped_column(
        ForeignKey("menus.id", ondelete="CASCADE"), index=True, nullable=False
    )
    alias: Mapped[str] = mapped_column(String(ALIAS_MAX_LENGTH), nullable=False)
    alias_key: Mapped[str] = mapped_column(String(ALIAS_MAX_LENGTH), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
