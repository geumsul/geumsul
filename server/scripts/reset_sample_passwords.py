"""샘플 사장님 계정 비밀번호 재설정 (#197) — sample01~30@example.com (seed_bulk 로 만든 계정) 만 바꾼다.

안전장치
- 대상은 이메일이 정확히 sample01@example.com ~ sample30@example.com 인 계정만. 데모 계정 등 다른 계정은 건드리지 않는다
- 비밀번호는 코드에 적지 않고, 로그·출력에도 남기지 않는다 (기본값 없음)
- 회원가입과 같은 규칙(UserCreate)으로 먼저 검사하고, 해시는 앱 로그인과 같은 hash_password 를 쓴다
- 전체를 한 트랜잭션으로 처리한다. 중간에 실패하면 아무것도 바뀌지 않는다

실행 (server/ 폴더에서. DB 는 seed_bulk 와 같이 .env 의 DATABASE_URL, 주소는 출력 안 함)
    python -m scripts.reset_sample_passwords --dry-run                  # DB 안 바꿈. 대상 계정 수만 출력
    $env:SAMPLE_PASSWORD="..."; python -m scripts.reset_sample_passwords  # 환경변수 값으로 변경
    python -m scripts.reset_sample_passwords                            # 환경변수가 없으면 두 번 입력 (화면에 안 보임)
"""
import argparse
import getpass
import os
import sys

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import app.models  # noqa: F401  ← 모든 모델을 등록해야 relationship 이 풀린다
from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate
from scripts.seed_bulk import EMAIL_FORMAT, SAMPLE_COUNT

TARGET_EMAILS = [EMAIL_FORMAT.format(n) for n in range(1, SAMPLE_COUNT + 1)]


class PasswordInputError(Exception):
    """비밀번호를 받지 못했거나 규칙에 맞지 않음. 메시지에 비밀번호 값을 넣지 않는다."""


def find_sample_users(db: Session) -> list[User]:
    """이메일이 TARGET_EMAILS 와 정확히 같은 계정만 찾는다."""
    return list(db.scalars(select(User).where(User.email.in_(TARGET_EMAILS)).order_by(User.email)))


def reset_sample_passwords(db: Session, password: str) -> tuple[int, int]:
    """샘플 계정 비밀번호를 한 트랜잭션으로 바꾼다. (변경 개수, 없는 계정 개수) 를 돌려준다."""
    try:
        users = find_sample_users(db)
        for user in users:
            user.hashed_password = hash_password(password)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return len(users), len(TARGET_EMAILS) - len(users)


def read_password() -> str:
    """환경변수 SAMPLE_PASSWORD → 없으면 getpass 로 두 번 입력. 규칙 검사까지 통과한 값만 돌려준다."""
    password = os.environ.get("SAMPLE_PASSWORD")
    if not password:
        try:
            password = getpass.getpass("새 비밀번호: ")
            confirm = getpass.getpass("새 비밀번호 확인: ")
        except (EOFError, KeyboardInterrupt):
            raise PasswordInputError("비밀번호 입력이 취소되었습니다.") from None
        if not password:
            raise PasswordInputError("비밀번호가 필요합니다. SAMPLE_PASSWORD 환경변수나 입력으로 넣어주세요.")
        if password != confirm:
            raise PasswordInputError("두 번 입력한 비밀번호가 다릅니다.")
    try:
        UserCreate(email=TARGET_EMAILS[0], password=password, name="샘플")
    except ValidationError:
        # ValidationError 메시지에는 입력값이 들어 있으므로 그대로 출력하지 않는다
        raise PasswordInputError("비밀번호가 규칙(8~64자)에 맞지 않습니다.") from None
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="샘플 계정(sample01~30@example.com) 비밀번호 재설정")
    parser.add_argument("--dry-run", action="store_true", help="DB 를 바꾸지 않고 대상 계정 수만 출력")
    args = parser.parse_args(argv)

    password = None
    if not args.dry_run:
        try:
            password = read_password()
        except PasswordInputError as e:
            parser.error(str(e))

    from app.db.session import SessionLocal  # 실제 DB 연결은 실행할 때만

    db = SessionLocal()
    try:
        if args.dry_run:
            print(f"[dry-run] 대상 계정 {len(find_sample_users(db))}개 (DB 는 바꾸지 않음)")
            return 0
        try:
            changed, missing = reset_sample_passwords(db, password)
        except SQLAlchemyError as e:
            # DB 오류 메시지에는 SQL 파라미터(해시)가 들어갈 수 있어 종류만 출력한다
            print(f"실패 — 아무것도 바뀌지 않았습니다 ({type(e).__name__})", file=sys.stderr)
            return 1
    finally:
        db.close()

    print(f"변경 {changed}개 / 없음 {missing}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
