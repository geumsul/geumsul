"""샘플 사장님 30명 시드 (#195) — 테스트 서버 DB 의 테이블마다 샘플 데이터가 30건 이상 되게 한다.

넣는 것 (계정마다)
- 사장님 계정 sample01~30@example.com + 가상 국내 카페 매장 (지역 다양하게)
- seed_demo 흐름 그대로: 거래처 5, 품목 13, 메뉴 6(+레시피), 14일 판매 업로드, 재고, 발주 1건 + 초안 2건
  거래처·메뉴 이름은 계정마다 조금씩 다르게, 메뉴 판매량도 매장마다 0.7~1.3배
- 추가: 매장 일정(단체 주문·행사·휴무) 1~2건, 메뉴 별칭 1~2건, 오늘 초안 수량 수정 1건(order_draft_item_logs), 알림 1~2건
- model_versions·forecasts 는 만들지 않는다 (AI 쪽 데이터)

안전장치
- 이메일은 sampleNN@example.com 만 쓴다. 기존 데모 계정은 건드리지 않는다
- 이미 있는 계정은 비밀번호가 맞고 매장 이름이 같을 때만 이어서 넣는다 (seed_demo 와 같은 확인)
- 여러 번 실행해도 된다. 이미 있는 것은 건너뛴다. 한 계정이 실패해도 나머지 계정은 계속한다

실행 (server/ 폴더에서. 비밀번호는 환경변수 또는 인자로, 코드에 적지 않는다. 30개 계정 모두 같은 비밀번호)
    python -m scripts.seed_bulk --dry-run                      # DB 안 씀. 빈 DB 기준 테이블별 예상 건수만 출력
    $env:SAMPLE_PASSWORD="..."; python -m scripts.seed_bulk     # 대상 DB 에 넣기 (.env 의 DATABASE_URL, 주소는 출력 안 함)
    python -m scripts.seed_bulk --password "..." --count 5     # 앞에서 5개 계정만
    python -m scripts.reset_sample_passwords                   # 샘플 계정 비밀번호만 새로 설정 (#197, SAMPLE_PASSWORD 또는 입력)
"""
import argparse
import copy
import os
import sys
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  ← 모든 모델을 등록해야 relationship 이 풀린다
from app.db.base import Base
from app.models.alert import Alert
from app.models.enums import StoreEventType
from app.models.inventory import Inventory
from app.models.menu import Menu
from app.models.menu_alias import MenuAlias
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.order_draft_item_log import OrderDraftItemLog
from app.models.product import Product
from app.models.store_event import StoreEvent
from app.schemas.order_draft import OrderDraftItemUpdate
from app.schemas.store_event import StoreEventCreate
from app.schemas.user import UserCreate
from app.services import user_service
from app.services.alert_service import AlertService
from app.services.dashboard_service import today_kst
from app.services.menu_alias_service import MenuAliasService
from app.services.order_draft_service import OrderDraftService
from app.services.store_event_service import StoreEventService
from app.services.store_service import StoreService
from scripts.seed_demo import MENUS, PRODUCTS, SUPPLIERS, SeedError, SeedReport, seed_demo

SAMPLE_COUNT = 30
EMAIL_FORMAT = "sample{:02d}@example.com"

# (동네, 매장 이름, 주소) — 모두 가상의 매장 이름. 주소의 번지도 가상
STORES = [
    ("망원", "망원 온기커피", "서울특별시 마포구 포은로 52"),
    ("성수", "성수 나무결로스터리", "서울특별시 성동구 연무장길 38"),
    ("익선", "익선 한옥다방", "서울특별시 종로구 수표로28길 17"),
    ("연남", "연남 소소한오후", "서울특별시 마포구 동교로 241"),
    ("역삼", "역삼 브루잉랩", "서울특별시 강남구 테헤란로 152"),
    ("을지로", "을지로 철공소커피", "서울특별시 중구 을지로 157"),
    ("해운대", "해운대 파도소리카페", "부산광역시 해운대구 달맞이길 117"),
    ("전포", "전포 골목커피", "부산광역시 부산진구 전포대로 209"),
    ("동성로", "동성로 하루한잔", "대구광역시 중구 동성로 33"),
    ("둔산", "둔산 봄날의카페", "대전광역시 서구 둔산로 120"),
    ("동명", "동명동 커피정원", "광주광역시 동구 동명로 26"),
    ("송도", "송도 바다결커피", "인천광역시 연수구 센트럴로 160"),
    ("행궁", "행궁동 담장카페", "경기도 수원시 팔달구 정조로 905"),
    ("판교", "판교 모닝브루", "경기도 성남시 분당구 판교역로 152"),
    ("일산", "일산 호수앞카페", "경기도 고양시 일산동구 호수로 595"),
    ("애월", "애월 귤빛커피", "제주특별자치도 제주시 애월읍 애월해안로 272"),
    ("서귀포", "서귀포 돌담카페", "제주특별자치도 서귀포시 이중섭로 18"),
    ("전주", "전주 한옥마을 차와빵", "전북특별자치도 전주시 완산구 태조로 44"),
    ("안목", "강릉 안목 커피바다", "강원특별자치도 강릉시 창해로 14"),
    ("춘천", "춘천 호반카페", "강원특별자치도 춘천시 공지로 255"),
    ("성안길", "청주 성안길 다락방", "충청북도 청주시 상당구 성안로 61"),
    ("신부동", "천안 신부동 커피가게", "충청남도 천안시 동남구 만남로 43"),
    ("태화강", "울산 태화강 카페나루", "울산광역시 중구 태화로 160"),
    ("영일대", "포항 영일대 커피등대", "경상북도 포항시 북구 해안로 189"),
    ("상남", "창원 상남동 오후세시", "경상남도 창원시 성산구 상남로 99"),
    ("돌산", "여수 돌산 노을카페", "전라남도 여수시 돌산읍 돌산로 3600"),
    ("황리단길", "경주 황리단길 기와카페", "경상북도 경주시 포석로 1080"),
    ("나성", "세종 나성동 커피숲", "세종특별자치시 나성북1로 12"),
    ("율하", "김해 율하 빵굽는카페", "경상남도 김해시 율하2로 30"),
    ("원도심", "목포 원도심 항구다방", "전라남도 목포시 해안로 249"),
]

# 거래처 이름 후보 (SUPPLIERS 순서와 같음). 우유 대리점은 동네 이름을 붙인다
SUPPLIER_NAMES = [
    ["빈스로스터리", "브라운빈 로스터스", "하루로스팅", "원두창고", "커피콩상회"],
    ["푸른목장 우유 {area}대리점", "새벽목장 유업 {area}대리점", "들녘우유 {area}대리점", "하얀목장 {area}대리점"],
    ["카페마트", "카페몰 도매", "포장나라", "일회용품백화점"],
    ["오븐하우스 베이커리", "아침빵공방", "밀가루정원 베이커리", "갓구운빵 납품"],
    ["달콤 디저트공방", "마카롱하우스", "케이크정원", "스위트랩"],
]

# 메뉴 이름 후보 (MENUS 순서와 같음, 각 4개). 분류(category)는 그대로 둔다 → 매장 일정이 분류로 연결됨
MENU_NAMES = [
    ["에스프레소 음료", "커피 음료", "하우스 커피", "에스프레소 커피"],
    ["브레드", "식사빵", "오늘의 빵", "베이커리 브레드"],
    ["샌드위치", "브런치 샌드위치", "델리 샌드위치", "수제 샌드위치"],
    ["양과자", "구움과자", "티타임 과자", "피낭시에·마들렌"],
    ["마카롱", "뚱카롱", "프렌치 마카롱", "수제 마카롱"],
    ["홀케이크", "생크림 홀케이크", "기념일 케이크", "주문 케이크"],
]

# POS 에 찍히는 이름 → 우리 메뉴(MENUS 몇 번째) 별칭 후보
ALIAS_OPTIONS = [
    ("아이스 아메리카노", 0),
    ("햄치즈 샌드위치", 2),
    ("마카롱 5구 세트", 4),
    ("생크림 케이크 1호", 5),
    ("버터 크루아상", 1),
    ("카페라떼", 0),
]

EVENT_TYPES = [StoreEventType.GROUP_ORDER, StoreEventType.EVENT, StoreEventType.CLOSED]

# --dry-run 에서 쓰는 가짜 비밀번호 (메모리 DB 에만 들어감)
DRY_RUN_PASSWORD = "dry-run-password-0000"


def _menu_option(index: int, slot: int) -> int:
    """메뉴 이름 후보 번호. 앞 3칸은 index 를 4진수 자리로 써서 30개 계정의 메뉴 이름 조합이 모두 다르게."""
    if slot < 3:
        return (index // 4 ** slot + slot) % 4
    return (index + slot) % 4


def build_account(index: int) -> dict:
    """index(0부터) 번째 샘플 계정의 이름·매장·거래처·품목·메뉴 구성."""
    area, store_name, address = STORES[index]
    suppliers = []
    supplier_rename = {}
    for slot, base in enumerate(SUPPLIERS):
        options = SUPPLIER_NAMES[slot]
        name = options[(index + slot) % len(options)].format(area=area)
        supplier_rename[base["name"]] = name
        suppliers.append({**base, "name": name, "contact_info": f"070-{4000 + index * 11:04d}-{1000 + slot * 137 + index:04d}"})

    product_specs = [{**spec, "supplier": supplier_rename[spec["supplier"]]} for spec in PRODUCTS]

    scale = 0.7 + (index * 7 % 13) / 20  # 매장 규모 0.7~1.3배
    menus = copy.deepcopy(MENUS)
    for slot, menu in enumerate(menus):
        menu["name"] = MENU_NAMES[slot][_menu_option(index, slot)]
        menu["daily"] = max(1, round(menu["daily"] * scale))

    return {
        "email": EMAIL_FORMAT.format(index + 1),
        "owner_name": f"샘플{index + 1:02d}",
        "area": area,
        "store_name": store_name,
        "address": address,
        "suppliers": suppliers,
        "product_specs": product_specs,
        "menus": menus,
    }


# ---------------------------------------------------------------- 추가 단계 (seed_demo 에 없는 것)

def _seed_events(db: Session, store_id: int, index: int, today: date, report: SeedReport) -> None:
    """매장 일정 1~2건 (짝수 계정은 2건). 일정이 하나라도 있으면 건너뛴다."""
    if db.query(StoreEvent.id).filter(StoreEvent.store_id == store_id).first():
        report.add("매장 일정", False)
        return
    kinds = [EVENT_TYPES[index % 3]] + ([EVENT_TYPES[(index + 1) % 3]] if index % 2 == 0 else [])
    for order, kind in enumerate(kinds):
        event_date = today + timedelta(days=3 + index % 4 + order * 4)
        if kind == StoreEventType.GROUP_ORDER:
            data = StoreEventCreate(event_date=event_date, event_type=kind, category="베이커리",
                                    quantity=10 + index % 5 * 5, memo="단체 주문: 근처 회사 오전 회의 간식")
        elif kind == StoreEventType.EVENT:
            data = StoreEventCreate(event_date=event_date, event_type=kind, category="디저트",
                                    multiplier=Decimal("1.5"), memo="디저트 1+1 행사")
        else:
            data = StoreEventCreate(event_date=event_date, event_type=kind, memo="매장 정기 휴무")
        StoreEventService.create(db, store_id, data)
        report.add("매장 일정", True)


def _seed_aliases(db: Session, store_id: int, index: int, menus: list[dict], report: SeedReport) -> None:
    """메뉴 별칭 1~2건 (홀수 번째 계정은 2건). 별칭이 하나라도 있으면 건너뛴다."""
    if db.query(MenuAlias.id).filter(MenuAlias.store_id == store_id).first():
        report.add("메뉴 별칭", False)
        return
    menu_ids = {m.name: m.id for m in db.query(Menu).filter(Menu.store_id == store_id, Menu.is_active.is_(True)).all()}
    picks = [ALIAS_OPTIONS[(index + n) % len(ALIAS_OPTIONS)] for n in range(1 + index % 2)]
    items = [(alias, menu_ids[menus[slot]["name"]]) for alias, slot in picks]
    MenuAliasService.save_aliases(db, store_id, items)
    for _ in items:
        report.add("메뉴 별칭", True)


def _seed_draft_edit(db: Session, store_id: int, owner_id: int, report: SeedReport) -> None:
    """대기 중인 초안의 첫 품목 수량을 1묶음 늘린다 (사장님 수정 → order_draft_item_logs). 이력이 있으면 건너뛴다."""
    if db.query(OrderDraftItemLog.id).filter(OrderDraftItemLog.store_id == store_id).first():
        report.add("초안 수량 수정", False)
        return
    draft = (
        db.query(OrderDraft)
        .filter(OrderDraft.store_id == store_id, OrderDraft.status == "PENDING")
        .order_by(OrderDraft.id.desc())
        .first()
    )
    item = draft and db.query(OrderDraftItem).filter(OrderDraftItem.draft_id == draft.id).order_by(OrderDraftItem.id).first()
    if not item:
        report.add("초안 수량 수정", False)
        return
    pack = db.query(Product.pack_size).filter(Product.id == item.product_id).scalar() or 1
    after = Decimal(item.suggested_quantity) + Decimal(pack)
    OrderDraftService.adjust_item_quantity(
        db, store_id, draft.id, item.id, OrderDraftItemUpdate(adjusted_quantity=after), user_id=owner_id
    )
    report.add("초안 수량 수정", True)


def _seed_alerts(db: Session, store_id: int, index: int, report: SeedReport) -> None:
    """알림 1~2건: 재고 부족 1건 + (홀수 번째 계정) 새 초안 1건. 알림이 하나라도 있으면 건너뛴다."""
    if db.query(Alert.id).filter(Alert.store_id == store_id).first():
        report.add("알림", False)
        return
    low = (
        db.query(Product.name)
        .join(Inventory, (Inventory.product_id == Product.id) & (Inventory.store_id == store_id))
        .filter(Product.store_id == store_id, Inventory.quantity < Product.safety_stock)
        .order_by(Product.id)
        .first()
    )
    name = low[0] if low else "원두 (하우스 블렌드)"
    AlertService.create_alert(db, store_id, "LOW_STOCK", f"'{name}' 재고가 안전재고보다 적어요. 오늘 발주 초안을 확인해주세요.")
    report.add("알림", True)
    if index % 2 == 1:
        AlertService.create_alert(db, store_id, "NEW_DRAFT", "오늘 발주 초안이 준비됐어요. 수량을 확인하고 승인해주세요.")
        report.add("알림", True)


# ---------------------------------------------------------------- 전체

def seed_account(db: Session, index: int, password: str, today: date) -> SeedReport:
    """샘플 계정 1개 시드. seed_demo 흐름 + 추가 단계."""
    spec = build_account(index)
    report = seed_demo(
        db, spec["email"], password, spec["owner_name"], today,
        store_name=spec["store_name"], address=spec["address"],
        suppliers=spec["suppliers"], product_specs=spec["product_specs"], menus=spec["menus"],
    )
    owner = user_service.get_by_email(db, spec["email"])
    store = StoreService.get_by_owner(db, owner.id)
    _seed_events(db, store.id, index, today, report)
    _seed_aliases(db, store.id, index, spec["menus"], report)
    _seed_draft_edit(db, store.id, owner.id, report)
    _seed_alerts(db, store.id, index, report)
    return report


def seed_bulk(
    db: Session, password: str, count: int = SAMPLE_COUNT, today: date | None = None
) -> tuple[dict[str, SeedReport], list[tuple[str, str]]]:
    """샘플 계정 count 개 시드. (계정별 결과, 실패 목록[(이메일, 이유)]). 실패한 계정은 되돌리고 다음 계정을 계속한다."""
    if not 1 <= count <= SAMPLE_COUNT:
        raise ValueError(f"count 는 1~{SAMPLE_COUNT} 이어야 합니다.")
    today = today or today_kst()
    reports: dict[str, SeedReport] = {}
    failures: list[tuple[str, str]] = []
    for index in range(count):
        email = EMAIL_FORMAT.format(index + 1)
        try:
            reports[email] = seed_account(db, index, password, today)
        except (SeedError, ValidationError, HTTPException) as error:
            db.rollback()
            failures.append((email, str(getattr(error, "detail", error))))
    return reports, failures


def table_counts(db: Session) -> dict[str, int]:
    """테이블별 행 수 (alembic_version 은 모델이 아니라 포함되지 않음)."""
    return {table.name: db.execute(select(func.count()).select_from(table)).scalar() for table in Base.metadata.sorted_tables}


def simulate_counts(count: int = SAMPLE_COUNT, today: date | None = None) -> dict[str, int]:
    """빈 메모리 DB(SQLite)에 시드를 돌려 테이블별로 생길 건수를 센다. 대상 DB 에는 연결하지 않는다."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    try:
        Base.metadata.create_all(bind=engine)
        db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
        try:
            _, failures = seed_bulk(db, DRY_RUN_PASSWORD, count, today)
            if failures:
                raise SeedError(f"예상 건수 계산 중 실패: {failures[:3]}")
            return table_counts(db)
        finally:
            db.close()
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="샘플 사장님 계정 여러 개 시드 (여러 번 실행해도 중복 없음)")
    parser.add_argument("--password", default=os.getenv("SAMPLE_PASSWORD"), help="샘플 계정 공통 비밀번호 (기본: 환경변수 SAMPLE_PASSWORD)")
    parser.add_argument("--count", type=int, default=SAMPLE_COUNT, choices=range(1, SAMPLE_COUNT + 1), metavar=f"1~{SAMPLE_COUNT}",
                        help=f"앞에서부터 몇 개 계정 (기본 {SAMPLE_COUNT})")
    parser.add_argument("--dry-run", action="store_true", help="DB 에 쓰지 않고 빈 DB 기준 테이블별 예상 건수만 출력")
    args = parser.parse_args(argv)

    if args.dry_run:
        counts = simulate_counts(args.count)
        print(f"[dry-run] 샘플 계정 {args.count}개 ({EMAIL_FORMAT.format(1)} ~ {EMAIL_FORMAT.format(args.count)}) 예상 생성 건수")
        print("빈 DB 기준. 대상 DB 에 이미 있는 샘플 계정의 데이터는 건너뛰므로 실제로는 이보다 적을 수 있다. 대상 DB 에는 연결하지 않음\n")
        print("| 테이블 | 예상 건수 |\n|---|---|")
        for name in sorted(counts):
            print(f"| {name} | {counts[name]:,} |")
        return 0

    if not args.password:
        parser.error("샘플 계정 비밀번호가 필요합니다. SAMPLE_PASSWORD 환경변수나 --password 로 넣어주세요.")
    try:
        UserCreate(email=EMAIL_FORMAT.format(1), password=args.password, name="샘플")  # 비밀번호 규칙 먼저 확인
    except ValidationError:
        parser.error("비밀번호가 규칙(8~64자)에 맞지 않습니다.")

    from app.db.session import SessionLocal  # 실제 DB 연결은 실행할 때만

    db = SessionLocal()
    try:
        reports, failures = seed_bulk(db, args.password, args.count)
    finally:
        db.close()

    for email, report in reports.items():
        print(f"{email}: 생성 {sum(report.created.values())} / 건너뜀 {sum(report.skipped.values())}")
    for email, reason in failures:
        print(f"{email}: 실패 — {reason}", file=sys.stderr)
    print(f"샘플 시드 완료 — 성공 {len(reports)}개, 실패 {len(failures)}개")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
