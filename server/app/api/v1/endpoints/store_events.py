"""매장 일정 API (#141) — 단체 주문·행사·휴무를 미리 입력해서 발주 초안에 반영한다."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentStore, DbSession
from app.schemas.store_event import StoreEventCreate, StoreEventResponse
from app.services.store_event_service import StoreEventService

router = APIRouter()


@router.post("/", response_model=StoreEventResponse, status_code=status.HTTP_201_CREATED)
def create_store_event(data: StoreEventCreate, store: CurrentStore, db: DbSession):
    """일정 등록.

    - GROUP_ORDER(단체 주문): category, quantity(> 0) 필수
    - EVENT(행사): category, multiplier(> 0) 필수
    - CLOSED(휴무): category·quantity·multiplier 없음 (매장 전체)
    - 유형별 값이 틀리면 422, 판매 중인 메뉴가 없는 분류면 400
    """
    return StoreEventService.create(db, store.id, data)


@router.get("/", response_model=List[StoreEventResponse])
def get_store_events(
    store: CurrentStore,
    db: DbSession,
    date_from: Optional[date] = Query(default=None, alias="from", description="시작일 YYYY-MM-DD (포함)"),
    date_to: Optional[date] = Query(default=None, alias="to", description="종료일 YYYY-MM-DD (포함)"),
):
    """내 매장 일정 목록 (날짜순). from 이 to 보다 늦으면 400."""
    return StoreEventService.get_events(db, store.id, date_from, date_to)


@router.delete("/{event_id}")
def delete_store_event(event_id: int, store: CurrentStore, db: DbSession):
    """일정 삭제. 다른 매장의 일정은 404."""
    StoreEventService.delete(db, store.id, event_id)
    return {"message": "일정이 삭제되었습니다."}