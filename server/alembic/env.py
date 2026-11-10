"""Alembic 실행 설정.

DB 주소는 alembic.ini 가 아니라 server/.env 의 DATABASE_URL 을 사용한다.
(비밀번호가 깃에 올라가지 않게 하기 위함)
"""
from logging.config import fileConfig

from sqlalchemy import create_engine, pool

from alembic import context
from app.core.config import settings
from app.db.base import Base
import app.models  # noqa: F401  ← 모든 모델을 metadata 에 등록 (빠지면 autogenerate 가 테이블을 drop 함!)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# autogenerate 가 비교할 대상 = 우리 ORM 모델들
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """DB 접속 없이 SQL 문만 출력 (alembic upgrade head --sql)."""
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """실제 DB 에 접속해서 마이그레이션 실행."""
    connectable = create_engine(settings.DATABASE_URL, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,  # 컬럼 타입 변경도 감지
            render_as_batch=connection.dialect.name == "sqlite",  # SQLite 에서 컬럼 변경 지원
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()