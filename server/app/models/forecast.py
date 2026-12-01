"""model_versions / forecasts 테이블 — AI 수요 예측 결과.

카페는 "메뉴 판매량"을 예측하고, 재료 수요는 레시피(menu_recipes)로 환산한다.

예) 2026-12-02 아이스 아메리카노 예측 41.2잔 (구간 30.5 ~ 52.0)
    model_versions: (id=1, name="menu_demand", version="2026.12.01", algorithm="prophet", is_active=true)
    forecasts:      (menu_id=아이스 아메리카노, model_version_id=1, target_date=2026-12-02,
                     predicted_qty=41.2, lower_qty=30.5, upper_qty=52.0)

AI(Prophet) 출력 (ds, predicted_qty, lower_qty, upper_qty) 에서 ds → target_date.
같은 (메뉴, 날짜, 모델 버전)으로 다시 예측하면 새 행을 만들지 않고 덮어쓴다(upsert).
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ModelVersion(Base):
    """학습된 예측 모델 버전. 매장과 무관한 전역 테이블."""

    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_model_versions_name_version"),
        # 모델 종류(name)별로 활성 버전은 1개만 → 부분 유니크 인덱스
        Index(
            "uq_model_versions_name_active",
            "name",
            unique=True,
            postgresql_where=text("is_active"),
            sqlite_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)        # 모델 종류 (예: menu_demand)
    version: Mapped[str] = mapped_column(String(50), nullable=False)     # 버전 (예: 2026.12.01)
    algorithm: Mapped[str] = mapped_column(String(50), nullable=False)   # 알고리즘 (예: prophet, lightgbm)
    # 평가 지표 (예: {"mape": 0.18, "rmse": 4.2}). PostgreSQL 에서는 jsonb, 테스트(SQLite)에서는 JSON
    metrics: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    trained_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Forecast(Base):
    """메뉴별·날짜별 예측 판매량."""

    __tablename__ = "forecasts"
    __table_args__ = (
        # 재실행 시 upsert 기준
        UniqueConstraint(
            "menu_id", "target_date", "model_version_id",
            name="uq_forecasts_menu_id_target_date_model_version_id",
        ),
        # "우리 매장 내일~7일 예측" 조회용
        Index("ix_forecasts_store_id_target_date", "store_id", "target_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    # 메뉴는 논리 삭제(is_active=false)라 예측 기록이 남아 있어도 된다
    menu_id: Mapped[int] = mapped_column(ForeignKey("menus.id", ondelete="RESTRICT"), nullable=False)
    model_version_id: Mapped[int] = mapped_column(
        ForeignKey("model_versions.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    target_date: Mapped[date] = mapped_column(Date, nullable=False)                  # 예측 대상 날짜 (AI 의 ds)
    predicted_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)   # 예측 판매량 (yhat)
    lower_qty: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3))             # 예측 하한 (콜드 스타트면 null 가능)
    upper_qty: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3))             # 예측 상한
    # 판매 이력이 부족해 규칙·평균값 등으로 대신 예측했으면 true
    is_cold_start: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    model_version: Mapped["ModelVersion"] = relationship()
