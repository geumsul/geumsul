"""AI 예측 결과 적재/조회 (#58).

적재 (POST /forecasts/bulk, AI 배치 → 서버)
- model_version 은 (name, version) 으로 찾고 없으면 만든다
- activate=true 면 같은 name 의 기존 활성 버전을 끄고 이 버전을 켠다
- items 는 (menu_id, target_date, model_version_id) 기준 upsert: 있으면 덮어쓰고 없으면 넣는다
- 하나라도 잘못되면 전체 취소 (commit 1번)

조회 (GET /forecasts, 사장님)
- 내 매장 + 활성 모델 버전의 예측만
"""
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.forecast import Forecast, ModelVersion
from app.models.menu import Menu
from app.models.store import Store
from app.schemas.forecast import ForecastBulkIn, ModelVersionIn
from app.services.dashboard_service import today_kst

DEFAULT_RANGE_DAYS = 7   # from/to 를 안 주면 오늘부터 7일
MAX_RANGE_DAYS = 92      # 한 번에 조회할 수 있는 최대 기간


class ForecastService:
    @staticmethod
    def _get_or_create_model_version(db: Session, data: ModelVersionIn) -> ModelVersion:
        version = (
            db.query(ModelVersion)
            .filter(ModelVersion.name == data.name, ModelVersion.version == data.version)
            .first()
        )
        if version is None:
            version = ModelVersion(name=data.name, version=data.version, is_active=False)
            db.add(version)
        version.algorithm = data.algorithm
        if data.metrics is not None:
            # 보낸 키만 저장 (날짜는 문자열, 기간 키는 from/to)
            version.metrics = data.metrics.model_dump(mode="json", by_alias=True, exclude_unset=True)
        if data.trained_at is not None:
            version.trained_at = data.trained_at
        db.flush()

        if data.activate and not version.is_active:
            # 같은 name 의 활성 버전은 1개만 (부분 유니크 인덱스) → 먼저 끄고 flush 한 뒤 켠다
            db.query(ModelVersion).filter(
                ModelVersion.name == data.name,
                ModelVersion.is_active.is_(True),
                ModelVersion.id != version.id,
            ).update({ModelVersion.is_active: False}, synchronize_session=False)
            db.flush()
            version.is_active = True
            db.flush()
        return version

    @staticmethod
    def register_model_version(db: Session, data: ModelVersionIn) -> ModelVersion:
        """예측 행 없이 모델 버전·지표만 등록/갱신 (#180). 기준선처럼 forecasts 에 넣으면 안 되는 모델용."""
        try:
            version = ForecastService._get_or_create_model_version(db, data)
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(version)
        return version

    @staticmethod
    def _validate(db: Session, data: ForecastBulkIn) -> None:
        if db.get(Store, data.store_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="매장을 찾을 수 없습니다.")

        # 같은 (메뉴, 날짜)가 한 요청에 두 번 → 어느 값을 쓸지 모호하므로 거절
        seen, duplicates = set(), set()
        for item in data.items:
            key = (item.menu_id, item.ds)
            (duplicates if key in seen else seen).add(key)
        if duplicates:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "같은 메뉴·날짜가 요청에 두 번 이상 들어 있습니다.",
                    "duplicates": [{"menu_id": m, "ds": d.isoformat()} for m, d in sorted(duplicates)],
                },
            )

        # menu_id 는 서버 menus.id, 그리고 해당 매장의 메뉴여야 함
        menu_ids = {item.menu_id for item in data.items}
        owned = {
            menu_id
            for (menu_id,) in db.query(Menu.id).filter(Menu.store_id == data.store_id, Menu.id.in_(menu_ids))
        }
        invalid = sorted(menu_ids - owned)
        if invalid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "해당 매장의 메뉴가 아닌 menu_id 가 있습니다.", "invalid_menu_ids": invalid},
            )

    @staticmethod
    def bulk_upsert(db: Session, data: ForecastBulkIn) -> dict:
        ForecastService._validate(db, data)
        try:
            version = ForecastService._get_or_create_model_version(db, data.model_version)

            # inserted / updated 를 세기 위해 이미 있는 (메뉴, 날짜) 를 먼저 조회
            menu_ids = {item.menu_id for item in data.items}
            dates = [item.ds for item in data.items]
            existing = set(
                db.query(Forecast.menu_id, Forecast.target_date).filter(
                    Forecast.model_version_id == version.id,
                    Forecast.menu_id.in_(menu_ids),
                    Forecast.target_date >= min(dates),
                    Forecast.target_date <= max(dates),
                )
            )

            rows = [
                {
                    "store_id": data.store_id,
                    "menu_id": item.menu_id,
                    "model_version_id": version.id,
                    "target_date": item.ds,
                    "predicted_qty": item.predicted_qty,
                    "lower_qty": item.lower_qty,
                    "upper_qty": item.upper_qty,
                    "is_cold_start": item.is_cold_start,
                }
                for item in data.items
            ]
            insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
            stmt = insert(Forecast).values(rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["menu_id", "target_date", "model_version_id"],
                set_={
                    "predicted_qty": stmt.excluded.predicted_qty,
                    "lower_qty": stmt.excluded.lower_qty,
                    "upper_qty": stmt.excluded.upper_qty,
                    "is_cold_start": stmt.excluded.is_cold_start,
                    "generated_at": func.now(),
                },
            )
            db.execute(stmt)
            db.commit()
        except Exception:
            db.rollback()
            raise

        updated = sum(1 for item in data.items if (item.menu_id, item.ds) in existing)
        return {"model_version_id": version.id, "inserted": len(rows) - updated, "updated": updated}

    @staticmethod
    def get_forecasts(
        db: Session,
        store_id: int,
        date_from: date | None = None,
        date_to: date | None = None,
        menu_id: int | None = None,
        model_name: str | None = None,
    ) -> list[dict]:
        date_from = date_from or today_kst()
        date_to = date_to or date_from + timedelta(days=DEFAULT_RANGE_DAYS - 1)
        if date_to < date_from:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="to 는 from 보다 빠를 수 없습니다.")
        if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"조회 기간은 최대 {MAX_RANGE_DAYS}일입니다.",
            )

        query = (
            db.query(Forecast, Menu.name, ModelVersion.name, ModelVersion.version)
            .join(Menu, Forecast.menu_id == Menu.id)
            .join(ModelVersion, Forecast.model_version_id == ModelVersion.id)
            .filter(
                Forecast.store_id == store_id,
                ModelVersion.is_active.is_(True),
                Forecast.target_date >= date_from,
                Forecast.target_date <= date_to,
            )
        )
        if menu_id is not None:
            query = query.filter(Forecast.menu_id == menu_id)
        if model_name:
            query = query.filter(ModelVersion.name == model_name)

        rows = query.order_by(Forecast.target_date, Forecast.menu_id, Forecast.model_version_id).all()
        return [
            {
                "id": f.id,
                "menu_id": f.menu_id,
                "menu_name": menu_name,
                "target_date": f.target_date,
                "predicted_qty": f.predicted_qty,
                "lower_qty": f.lower_qty,
                "upper_qty": f.upper_qty,
                "is_cold_start": f.is_cold_start,
                "model_version_id": f.model_version_id,
                "model_name": model_name,
                "model_version": model_version,
                "generated_at": f.generated_at,
            }
            for f, menu_name, model_name, model_version in rows
        ]

    @staticmethod
    def list_model_versions(db: Session, name: str | None = None) -> list[ModelVersion]:
        """모델 버전 목록 (#107, 예측 성능 화면). 전역 테이블이라 매장 필터 없음. 최신순."""
        query = db.query(ModelVersion)
        if name:
            query = query.filter(ModelVersion.name == name)
        return query.order_by(ModelVersion.created_at.desc(), ModelVersion.id.desc()).all()
