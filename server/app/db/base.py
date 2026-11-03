"""모든 ORM 모델의 부모 클래스.

새 모델을 만들면 아래 import 목록에 추가해야 create_all 이 테이블을 만든다.
"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# --- 모델 등록 (순환 import 방지를 위해 파일 맨 아래에 둔다) ---
from app.models import user  # noqa: E402,F401
