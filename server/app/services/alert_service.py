from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.alert import Alert

class AlertService:
    @staticmethod
    def get_alerts(db: Session, store_id: int, unread_only: bool = False):
        query = db.query(Alert).filter(Alert.store_id == store_id)
        
        # unread_only가 True면 안 읽은 알림만 필터링
        if unread_only:
            query = query.filter(Alert.is_read == False)
            
        return query.order_by(Alert.created_at.desc()).all()

    @staticmethod
    def mark_as_read(db: Session, alert_id: int, store_id: int):
        alert = db.query(Alert).filter(Alert.id == alert_id, Alert.store_id == store_id).first()
        if not alert:
            raise HTTPException(status_code=404, detail="알림을 찾을 수 없습니다.")
        
        # 읽음 상태로 변경
        alert.is_read = True
        db.commit()
        db.refresh(alert)
        return alert