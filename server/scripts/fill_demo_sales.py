"""데모 매장 최근 판매 채우기 (#151) — 비어 있는 날짜에만 메뉴별 일 판매를 넣는다.

왜 필요한가
- 데모 시드(seed_demo.py)는 시드한 날 기준 14일 판매만 넣는다 → 날짜가 지나면 최근 판매가 비어서
  홈 판매 추이, AI 학습용 판매 조회(GET /sales/daily, #150)가 어색해진다.

무엇을 넣나
- 기간: 어제까지 최근 days 일 (기본 28일, 한국 시간). --include-today 면 오늘까지
- 그 기간에서 판매 기록이 **하나도 없는 날짜만** 채운다 → 여러 번 실행해도 중복 없음
- 판매량 = 시드와 같은 평일 평균 × 요일 배수 × 변동(±15%). 변동은 (날짜, 메뉴)마다 고정이라 언제 실행해도 같은 값
- 매출 = 메뉴 가격 × 수량 (판매 업로드에서 매출 칸이 없을 때와 같음)
- 시드 MENUS 에 없는 메뉴는 건너뛰고 알려 준다

판매 기록만 넣는다 (재고는 건드리지 않음, PM 결정 #151)
- 판매 업로드 경로(process_csv_upload)는 레시피대로 현재 재고를 차감하는데, 지난 날짜 판매를 지금 재고에서 한꺼번에 빼면
  재고가 모자라 실패하거나, 실행할 때마다 현재 재고·오늘 초안이 바뀐다. 그래서 sales 행만 넣는다
- 따라서 이 스크립트로 넣은 판매는 inventory_logs·sales_uploads 이력이 없다

실행 (server/ 폴더에서. 계정 정보는 환경변수 또는 인자로, 코드에 적지 않는다)
    $env:DEMO_EMAIL="demo@example.com"; $env:DEMO_PASSWORD="..."; python -m scripts.fill_demo_sales
    python -m scripts.fill_demo_sales --days 28 --include-today
EC2 는 docs/deploy-ec2.md 참고. 대상 DB 는 서버와 같은 DATABASE_URL 이다 (주소는 출력하지 않음).
"""
import argparse
import os
import random
import sys
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, Optional

from sqlalchemy.orm import Session

import app.models  # noqa: F401  ← 모든 모델을 등록해야 relationship 이 풀린다
from app.models.menu import Menu
from app.models.sale import Sale
from app.services import user_service
from app.services.dashboard_service import today_kst
from app.services.store_service import StoreService
from scripts.seed_demo import MENUS, RANDOM_SEED, STORE_NAME, SeedError, weekday_factor

DEFAULT_DAYS = 28


def daily_quantity(spec: dict, day: date) -> int:
    """시드와 같은 규칙의 하루 판매 수량. (날짜, 메뉴)마다 고정된 변동(±15%)."""
    rng = random.Random(f"{RANDOM_SEED}-{day.isoformat()}-{spec['name']}")
    return round(spec["daily"] * weekday_factor(spec, day.weekday()) * rng.uniform(0.85, 1.15))


def find_demo_store_id(db: Session, email: str, password: str) -> int:
    """데모 계정(비밀번호 확인)의 데모 매장 id. 다른 계정·매장에는 넣지 않는다."""
    user = user_service.authenticate(db, email, password)
    if user is None:
        raise SeedError("데모 계정 이메일 또는 비밀번호가 맞지 않습니다.")
    store = StoreService.get_by_owner(db, user.id)
    if store is None:
        raise SeedError("데모 계정에 매장이 없습니다. 먼저 python -m scripts.seed_demo 를 실행하세요.")
    if store.name != STORE_NAME:
        raise SeedError(f"데모 매장('{STORE_NAME}')이 아니라서 넣지 않습니다: '{store.name}'")
    return store.id


def fill_demo_sales(
    db: Session, store_id: int, today: date, days: int = DEFAULT_DAYS, include_today: bool = False
) -> dict:
    """비어 있는 날짜에 메뉴별 일 판매를 넣고 한 번에 commit. 요약 dict 를 돌려준다."""
    end = today if include_today else today - timedelta(days=1)
    start = end - timedelta(days=days - 1)

    filled = {
        day for (day,) in db.query(Sale.sale_date)
        .filter(Sale.store_id == store_id, Sale.sale_date >= start, Sale.sale_date <= end)
        .distinct()
    }
    spec_by_name = {spec["name"]: spec for spec in MENUS}
    menus = (
        db.query(Menu)
        .filter(Menu.store_id == store_id, Menu.is_active.is_(True))
        .order_by(Menu.id)
        .all()
    )
    known = [m for m in menus if m.name in spec_by_name]
    unknown = [m.name for m in menus if m.name not in spec_by_name]

    added_dates, rows = [], 0
    for offset in range(days):
        day = start + timedelta(days=offset)
        if day in filled:
            continue
        added_dates.append(day)
        for menu in known:
            quantity = daily_quantity(spec_by_name[menu.name], day)
            if quantity <= 0:
                continue
            db.add(Sale(
                store_id=store_id, menu_id=menu.id, sale_date=day,
                quantity=Decimal(quantity), revenue=(menu.price or 0) * quantity,
            ))
            rows += 1
    db.commit()
    return {
        "start": start,
        "end": end,
        "added_dates": added_dates,
        "skipped_dates": sorted(filled),
        "rows": rows,
        "unknown_menus": unknown,
    }


def main(argv: Optional[list[str]] = None, session_factory: Optional[Callable[[], Session]] = None) -> int:
    parser = argparse.ArgumentParser(description="데모 매장 최근 판매 채우기 (빈 날짜만, 여러 번 실행해도 중복 없음, #151)")
    parser.add_argument("--email", default=os.getenv("DEMO_EMAIL"), help="데모 계정 이메일 (기본: 환경변수 DEMO_EMAIL)")
    parser.add_argument("--password", default=os.getenv("DEMO_PASSWORD"), help="데모 계정 비밀번호 (기본: 환경변수 DEMO_PASSWORD)")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help=f"채울 기간 일수 (기본 {DEFAULT_DAYS})")
    parser.add_argument("--include-today", action="store_true", help="오늘까지 채움 (기본: 어제까지)")
    args = parser.parse_args(argv)
    if not args.email or not args.password:
        parser.error("데모 계정 이메일·비밀번호가 필요합니다. DEMO_EMAIL / DEMO_PASSWORD 환경변수나 --email / --password 로 넣어주세요.")
    if args.days < 1:
        parser.error("--days 는 1 이상이어야 합니다.")

    if session_factory is None:
        from app.db.session import SessionLocal  # 실제 DB 연결은 실행할 때만
        session_factory = SessionLocal

    db = session_factory()
    try:
        store_id = find_demo_store_id(db, args.email, args.password)
        result = fill_demo_sales(db, store_id, today_kst(), args.days, args.include_today)
    except SeedError as error:
        db.rollback()
        print(f"중단: {error}", file=sys.stderr)
        return 1
    finally:
        db.close()

    print(f"데모 판매 채우기 완료 — 매장 '{STORE_NAME}', 기간 {result['start']} ~ {result['end']}")
    print(f"- 채운 날짜 {len(result['added_dates'])}일, 판매 {result['rows']}행")
    print(f"- 이미 판매가 있어 건너뛴 날짜 {len(result['skipped_dates'])}일")
    if result["unknown_menus"]:
        print(f"- 시드에 없는 메뉴라 건너뜀: {', '.join(result['unknown_menus'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
