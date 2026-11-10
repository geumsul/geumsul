"""여러 라우터에서 공통으로 쓰는 의존성 (DB 세션, 로그인 유저, 내 매장)."""
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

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