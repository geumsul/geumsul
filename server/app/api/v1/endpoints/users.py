from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.schemas.user import UserResponse

router = APIRouter()


@router.get("/me", response_model=UserResponse)
def read_me(current_user: CurrentUser):
    """로그인한 내 정보 (Authorization: Bearer <token> 필요)."""
    return current_user
