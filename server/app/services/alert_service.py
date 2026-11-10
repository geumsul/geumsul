from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.alert import Alert


class AlertService:
    @staticmethod
    def get_alerts(
        db: Session,
        store_id: int,
        unread_only: bool = False,
        alert_type: str | None = None,
        limit: int = 50,
    ) -> list[Alert]:
        query = db.query(Alert).filter(Alert.store_id == store_id)
        if unread_only:
            query = query.filter(Alert.is_read.is_(False))
        if alert_type:
            query = query.filter(Alert.alert_type == alert_type)
        return query.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(limit).all()

    @staticmethod
    def count_unread(db: Session, store_id: int) -> int:
        return (
            db.query(Alert)
            .filter(Alert.store_id == store_id, Alert.is_read.is_(False))
            .count()
        )

    @staticmethod
    def update_alert(db: Session, store_id: int, alert_id: int, is_read: bool) -> Alert:
        # 다른 매장의 알림은 "없는 것"으로 취급 → 404
        alert = db.query(Alert).filter(Alert.id == alert_id, Alert.store_id == store_id).first()
        if not alert:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="알림을 찾을 수 없습니다.")
        alert.is_read = is_read
        db.commit()
        db.refresh(alert)
        return alert

    @staticmethod
    def mark_all_read(db: Session, store_id: int) -> int:
        updated = (
            db.query(Alert)
            .filter(Alert.store_id == store_id, Alert.is_read.is_(False))
            .update({Alert.is_read: True}, synchronize_session=False)
        )
        db.commit()
        return updated

    @staticmethod
    def create_alert(db: Session, store_id: int, alert_type: str, message: str) -> Alert:
        """알림 생성. 나중에 AI 이상탐지·재고 부족 감지 로직에서 이 함수를 부르면 된다."""
        alert = Alert(store_id=store_id, alert_type=alert_type, message=message, is_read=False)
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert