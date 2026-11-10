"""홈 대시보드 API — 로그인한 사장님 매장의 요약 정보."""
from fastapi import APIRouter

from app.api.deps import CurrentStore, DbSession
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard_service import DashboardService

router = APIRouter()


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(store: CurrentStore, db: DbSession):
    """홈 화면 요약: 발주 대기, 재고 부족, 이번 주 발주, 오늘 매출, 안 읽은 알림."""
    return DashboardService.get_summary(db, store.id)