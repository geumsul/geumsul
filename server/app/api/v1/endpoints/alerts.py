"""이상탐지 알림 API — 로그인한 사장님 매장의 알림만 다룬다."""
from typing import List, Optional

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentStore, DbSession
from app.schemas.alert import AlertCountResponse, AlertReadAllResult, AlertResponse, AlertUpdate
from app.services.alert_service import AlertService

router = APIRouter()


@router.get("/", response_model=List[AlertResponse])
def get_alerts(
    store: CurrentStore,
    db: DbSession,
    unread_only: bool = Query(default=False, description="true 면 안 읽은 알림만"),
    alert_type: Optional[str] = Query(default=None, description="예: LOW_STOCK, SALES_SPIKE"),
    limit: int = Query(default=50, ge=1, le=200),
):
    """알림 목록 (최신순)."""
    return AlertService.get_alerts(db, store.id, unread_only, alert_type, limit)


@router.get("/unread-count", response_model=AlertCountResponse)
def get_unread_count(store: CurrentStore, db: DbSession):
    """안 읽은 알림 개수 (앱 상단 알림 배지용)."""
    return {"unread_count": AlertService.count_unread(db, store.id)}


@router.post("/read-all", response_model=AlertReadAllResult)
def mark_all_read(store: CurrentStore, db: DbSession):
    """내 매장 알림 전체 확인 처리."""
    updated = AlertService.mark_all_read(db, store.id)
    return {"message": "모든 알림을 확인 처리했습니다.", "updated": updated}


@router.patch("/{alert_id}", response_model=AlertResponse)
def update_alert(
    alert_id: int, store: CurrentStore, db: DbSession, data: Optional[AlertUpdate] = None
):
    """알림 확인 처리. body 없이 보내면 읽음(is_read=true), {"is_read": false} 면 안 읽음으로."""
    is_read = data.is_read if data is not None else True
    return AlertService.update_alert(db, store.id, alert_id, is_read)


@router.post(
    "/dummy",
    response_model=AlertResponse,
    status_code=status.HTTP_201_CREATED,
    description="[테스트용] 시스템/AI 가 재고 부족 알림을 보냈다고 가정합니다.",
)
def create_dummy_alert(store: CurrentStore, db: DbSession):
    return AlertService.create_alert(
        db,
        store.id,
        alert_type="LOW_STOCK",
        message="[긴급] '신선한 양상추' 재고가 안전재고 미만으로 떨어졌습니다. 발주를 서둘러주세요!",
    )