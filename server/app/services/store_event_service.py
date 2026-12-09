"""매장 일정 등록·조회·삭제 (#141). 초안 반영은 draft_generation_service."""
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.menu import Menu
from app.models.store_event import StoreEvent
from app.schemas.store_event import StoreEventCreate


class StoreEventService:
    @staticmethod
    def create(db: Session, store_id: int, data: StoreEventCreate) -> StoreEvent:
        # 분류 오타로 아무 메뉴에도 반영되지 않는 일정을 막는다
        if data.category is not None:
            exists = (
                db.query(Menu.id)
                .filter(Menu.store_id == store_id, Menu.is_active.is_(True), Menu.category == data.category)
                .first()
            )
            if not exists:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"'{data.category}' 분류의 판매 중인 메뉴가 없습니다.",
                )
        event = StoreEvent(store_id=store_id, **data.model_dump())
        db.add(event)
        db.commit()
        db.refresh(event)
        return event

    @staticmethod
    def get_events(
        db: Session, store_id: int, date_from: date | None = None, date_to: date | None = None
    ) -> list[StoreEvent]:
        """날짜순 목록. date_from ~ date_to 는 양 끝 포함."""
        if date_from and date_to and date_from > date_to:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="조회 시작일(from)이 종료일(to)보다 늦습니다."
            )
        query = db.query(StoreEvent).filter(StoreEvent.store_id == store_id)
        if date_from:
            query = query.filter(StoreEvent.event_date >= date_from)
        if date_to:
            query = query.filter(StoreEvent.event_date <= date_to)
        return query.order_by(StoreEvent.event_date, StoreEvent.id).all()

    @staticmethod
    def get_events_in_period(db: Session, store_id: int, start: date, end: date) -> list[StoreEvent]:
        """초안 생성용: start ~ end(양 끝 포함) 일정."""
        return StoreEventService.get_events(db, store_id, start, end)

    @staticmethod
    def delete(db: Session, store_id: int, event_id: int) -> None:
        # 다른 매장의 일정은 "없는 것"으로 취급 → 404
        event = db.query(StoreEvent).filter(StoreEvent.id == event_id, StoreEvent.store_id == store_id).first()
        if not event:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="일정을 찾을 수 없습니다.")
        db.delete(event)
        db.commit()