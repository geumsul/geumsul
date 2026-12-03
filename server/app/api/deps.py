"""여러 라우터에서 공통으로 쓰는 의존성 (DB 세션, 로그인 유저, 내 매장)."""
import secrets
from typing import Annotated, Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.store import Store
from app.models.user import User
from app.services import user_service
from app.services.store_service import StoreService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(db: DbSession, token: Annotated[str, Depends(oauth2_scheme)]) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="인증 정보가 유효하지 않습니다.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise credentials_error

    user = user_service.get_by_id(db, user_id)
    if user is None or not user.is_active:
        raise credentials_error
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_store(db: DbSession, user: CurrentUser) -> Store:
    """로그인한 사장님의 매장. 매장 데이터를 다루는 모든 API 는 store_id 대신 이것을 쓴다."""
    store = StoreService.get_by_owner(db, user.id)
    if store is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="등록된 매장이 없습니다. 먼저 매장을 생성하세요.",
        )
    return store


CurrentStore = Annotated[Store, Depends(get_current_store)]


def verify_internal_token(
    x_internal_token: Annotated[Optional[str], Header(description="AI 배치 등 내부 호출용 키")] = None,
) -> None:
    """내부 API(AI 배치 예측 적재 등) 인증 (#58).

    - 서버에 INTERNAL_API_TOKEN 이 비어 있으면 503 (내부 API 꺼짐)
    - X-Internal-Token 헤더가 없거나 다르면 401
    """
    expected = settings.INTERNAL_API_TOKEN
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="내부 API 키가 설정되지 않아 사용할 수 없습니다.",
        )
    if not x_internal_token or not secrets.compare_digest(x_internal_token, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="내부 API 키가 올바르지 않습니다.")


InternalToken = Depends(verify_internal_token)