"""매장 API — 사장님 1명당 매장 1개. 매장 id 를 주소로 받지 않고 토큰으로 찾는다."""
from fastapi import APIRouter, status

from app.api.deps import CurrentStore, CurrentUser, DbSession
from app.schemas.store import StoreCreate, StoreResponse, StoreUpdate
from app.services.store_service import StoreService

router = APIRouter()


@router.post("/", response_model=StoreResponse, status_code=status.HTTP_201_CREATED)
def create_store(data: StoreCreate, user: CurrentUser, db: DbSession):
    """내 매장 등록 (이미 있으면 409)."""
    return StoreService.create_store(db, user, data)


@router.get("/me", response_model=StoreResponse)
def get_my_store(store: CurrentStore):
    """내 매장 조회 (없으면 404)."""
    return store


@router.put("/me", response_model=StoreResponse)
def update_my_store(data: StoreUpdate, store: CurrentStore, db: DbSession):
    """내 매장 수정 (보낸 필드만 변경)."""
    return StoreService.update_store(db, store, data)