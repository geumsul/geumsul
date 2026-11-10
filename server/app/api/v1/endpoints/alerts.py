from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.db.session import get_db
from app.schemas.alert import AlertResponse
from app.services.alert_service import AlertService
from app.models.alert import Alert

router = APIRouter()

@router.get("/", response_model=List[AlertResponse])
def get_alerts(store_id: int, unread_only: bool = False, db: Session = Depends(get_db)):
    return AlertService.get_alerts(db, store_id, unread_only)

@router.patch("/{alert_id}/read", response_model=AlertResponse)
def mark_alert_as_read(alert_id: int, store_id: int, db: Session = Depends(get_db)):
    return AlertService.mark_as_read(db, alert_id, store_id)

@router.post("/dummy", description="[테스트용] 시스템/AI가 경고 알림을 보냈다고 가정합니다.")
def create_dummy_alert(store_id: int, db: Session = Depends(get_db)):
    new_alert = Alert(
        store_id=store_id,
        alert_type="LOW_STOCK",
        message="[긴급] '신선한 양상추' 재고가 안전재고 미만으로 떨어졌습니다. 발주를 서둘러주세요!"
    )
    db.add(new_alert)
    db.commit()
    return {"message": "테스트용 알림이 전송되었습니다!"}