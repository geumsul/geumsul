"""데모 데이터 시드 — 시연·프론트 확인용 카페 매장 데이터를 한 번에 넣는다 (#74).

넣는 것
- 데모 사장님 계정 + 매장 "오더핏 커피 본점"
- 거래처 3곳, 품목 12개 (단위·카테고리·묶음 단위·단가·안전재고·리드타임 포함)
- 메뉴 8개 + 레시피
- 최근 14일(오늘 포함) 메뉴 판매 — 주말에 많고 날짜별로 조금씩 다름
- 현재 재고 — 일부 품목은 안전재고보다 적게 (홈 화면 "재고 부족"에 보임)
- 발주 1건(ORDERED, 입고 확인 시연용) + 발주 초안 1건(PENDING, 오늘 날짜)

여러 번 실행해도 된다. 이미 있는 것은 건너뛴다 (이름·존재 여부로 확인).
재고·판매는 서비스 함수(입고 → 판매 CSV 업로드 → 실사)를 거쳐서 넣으므로
inventory_logs(RECEIVE / SALE / ADJUST)와 sales_uploads 이력이 같이 남는다.
발주 초안은 만드는 서비스 함수가 없어서(AI 모듈 담당) 모델로 직접 넣고, 승인은 OrderDraftService 로 한다.

실행 (server/ 폴더에서, 계정 정보는 환경변수 또는 인자로. 코드에 적지 않는다)
    $env:DEMO_EMAIL="demo@example.com"; $env:DEMO_PASSWORD="..."; python -m scripts.seed_demo
    python -m scripts.seed_demo --email demo@example.com --password "..."
대상 DB 는 서버와 같은 .env 의 DATABASE_URL 이다. (주소는 출력하지 않음)
"""
import argparse
import math
import os
import random
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy.orm import Session

import app.models  # noqa: F401  ← 모든 모델을 등록해야 relationship 이 풀린다
from app.models.enums import PRODUCT_UNIT_LABELS, ProductUnit
from app.models.inventory import Inventory
from app.models.menu import Menu
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.product import Product
from app.models.sale import Sale
from app.models.supplier import Supplier
from app.schemas.inventory import InventoryReceive, InventoryStocktake
from app.schemas.menu import MenuCreate, RecipeItemIn
from app.schemas.product import ProductCreate
from app.schemas.store import StoreCreate
from app.schemas.supplier import SupplierCreate
from app.schemas.user import UserCreate
from app.services import user_service
from app.services.dashboard_service import today_kst
from app.services.inventory_service import InventoryService
from app.services.menu_service import MenuService
from app.services.order_draft_service import OrderDraftService
from app.services.product_service import ProductService
from app.services.sale_service import SaleService
from app.services.store_service import StoreService
from app.services.supplier_service import SupplierService

STORE_NAME = "오더핏 커피 본점"
STORE_ADDRESS = "서울특별시 마포구 양화로 45"
DEFAULT_OWNER_NAME = "데모 사장님"

SALES_DAYS = 14
RANDOM_SEED = 74  # 판매량 변동을 매번 똑같이 만들기 위한 고정값 (이슈 번호)

# 요일별 판매 배수 (월~일). 주말에 많고 금요일이 조금 많다
WEEKDAY_FACTOR = (0.85, 0.9, 0.95, 1.0, 1.15, 1.5, 1.4)

SUPPLIERS = [
    {"name": "빈스로스터리", "contact_info": "02-334-1201", "order_deadline": "17:00"},
    {"name": "서울우유 마포대리점", "contact_info": "02-715-3300", "order_deadline": "20:00"},
    {"name": "카페마트", "contact_info": "1588-7740", "order_deadline": "15:00"},
]

# target = 시드가 끝났을 때 현재 재고. target < safety_stock 이면 홈에서 "재고 부족"으로 보인다
PRODUCTS = [
    {"name": "원두 (하우스 블렌드)", "unit": "g", "category": "bean", "pack_size": 1000, "unit_price": 28000,
     "safety_stock": 3000, "lead_time": 2, "supplier": "빈스로스터리", "target": 2400},
    {"name": "디카페인 원두", "unit": "g", "category": "bean", "pack_size": 500, "unit_price": 17000,
     "safety_stock": 500, "lead_time": 3, "supplier": "빈스로스터리", "target": 900},
    {"name": "우유", "unit": "ml", "category": "dairy", "pack_size": 1000, "unit_price": 2900,
     "safety_stock": 10000, "lead_time": 1, "supplier": "서울우유 마포대리점", "target": 7000},
    {"name": "생크림", "unit": "ml", "category": "dairy", "pack_size": 1000, "unit_price": 7500,
     "safety_stock": 1000, "lead_time": 1, "supplier": "서울우유 마포대리점", "target": 1600},
    {"name": "바닐라 시럽", "unit": "ml", "category": "syrup", "pack_size": 1000, "unit_price": 12000,
     "safety_stock": 500, "lead_time": 3, "supplier": "카페마트", "target": 800},
    {"name": "카라멜 시럽", "unit": "ml", "category": "syrup", "pack_size": 1000, "unit_price": 12000,
     "safety_stock": 500, "lead_time": 3, "supplier": "카페마트", "target": 650},
    {"name": "초코 파우더", "unit": "g", "category": "powder", "pack_size": 1000, "unit_price": 15000,
     "safety_stock": 300, "lead_time": 3, "supplier": "카페마트", "target": 700},
    {"name": "얼음", "unit": "g", "category": "etc", "pack_size": 3000, "unit_price": 4000,
     "safety_stock": 6000, "lead_time": 1, "supplier": "카페마트", "target": 4500},
    {"name": "아이스컵 16oz", "unit": "ea", "category": "supply", "pack_size": 1000, "unit_price": 70000,
     "safety_stock": 300, "lead_time": 2, "supplier": "카페마트", "target": 180},
    {"name": "핫컵 12oz", "unit": "ea", "category": "supply", "pack_size": 1000, "unit_price": 60000,
     "safety_stock": 300, "lead_time": 2, "supplier": "카페마트", "target": 520},
    {"name": "컵 뚜껑", "unit": "ea", "category": "supply", "pack_size": 1000, "unit_price": 30000,
     "safety_stock": 500, "lead_time": 2, "supplier": "카페마트", "target": 900},
    {"name": "빨대", "unit": "ea", "category": "supply", "pack_size": 500, "unit_price": 9000,
     "safety_stock": 300, "lead_time": 2, "supplier": "카페마트", "target": 640},
]

# daily = 평일 하루 평균 판매 잔 수. recipe = {품목명: 한 잔에 드는 양}
_HOT = {"핫컵 12oz": 1, "컵 뚜껑": 1}
_ICE = {"아이스컵 16oz": 1, "컵 뚜껑": 1, "빨대": 1}
MENUS = [
    {"name": "아메리카노 (HOT)", "category": "커피", "price": 4000, "daily": 22,
     "recipe": {"원두 (하우스 블렌드)": 18, **_HOT}},
    {"name": "아메리카노 (ICE)", "category": "커피", "price": 4500, "daily": 40,
     "recipe": {"원두 (하우스 블렌드)": 18, "얼음": 150, **_ICE}},
    {"name": "카페라떼 (HOT)", "category": "커피", "price": 4800, "daily": 12,
     "recipe": {"원두 (하우스 블렌드)": 18, "우유": 200, **_HOT}},
    {"name": "카페라떼 (ICE)", "category": "커피", "price": 5000, "daily": 18,
     "recipe": {"원두 (하우스 블렌드)": 18, "우유": 180, "얼음": 120, **_ICE}},
    {"name": "바닐라라떼 (ICE)", "category": "커피", "price": 5500, "daily": 13,
     "recipe": {"원두 (하우스 블렌드)": 18, "우유": 180, "바닐라 시럽": 20, "얼음": 120, **_ICE}},
    {"name": "카라멜마키아또 (ICE)", "category": "커피", "price": 5800, "daily": 9,
     "recipe": {"원두 (하우스 블렌드)": 18, "우유": 180, "카라멜 시럽": 20, "얼음": 120, **_ICE}},
    {"name": "디카페인 아메리카노 (ICE)", "category": "커피", "price": 5000, "daily": 6,
     "recipe": {"디카페인 원두": 18, "얼음": 150, **_ICE}},
    {"name": "초코라떼 (HOT)", "category": "논커피", "price": 5300, "daily": 7,
     "recipe": {"초코 파우더": 30, "우유": 200, "생크림": 20, **_HOT}},
]

# 승인해서 ORDERED 발주로 만들 품목 (입고 확인 시연용) {품목명: 수량}
ORDERED_ITEMS = {"바닐라 시럽": 2000, "카라멜 시럽": 1000, "빨대": 500}


class SeedError(Exception):
    """시드를 계속하면 안 되는 상황 (다른 사람 계정, 비밀번호 불일치 등)."""


class SeedReport:
    """단계별로 몇 개 만들고 몇 개 건너뛰었는지."""

    def __init__(self) -> None:
        self.created: dict[str, int] = defaultdict(int)
        self.skipped: dict[str, int] = defaultdict(int)

    def add(self, step: str, created: bool) -> None:
        (self.created if created else self.skipped)[step] += 1

    def lines(self) -> list[str]:
        steps = list(dict.fromkeys([*self.created, *self.skipped]))
        return [f"- {step}: 생성 {self.created[step]} / 건너뜀 {self.skipped[step]}" for step in steps]


def _unit_label(unit: str) -> str:
    return PRODUCT_UNIT_LABELS[ProductUnit(unit)]


def _ceil_to_pack(amount: Decimal, pack_size: int) -> Decimal:
    """묶음 단위로 올림 (예: 2300g, 1000g 묶음 → 3000g)."""
    if amount <= 0:
        return Decimal("0")
    return Decimal(math.ceil(amount / pack_size) * pack_size)


def build_sales(today: date) -> list[tuple[date, str, int]]:
    """최근 14일(오늘 포함) 메뉴별 판매 수량. RANDOM_SEED 고정이라 같은 날짜면 결과가 같다."""
    rng = random.Random(RANDOM_SEED)
    start = today - timedelta(days=SALES_DAYS - 1)
    rows = []
    for offset in range(SALES_DAYS):
        day = start + timedelta(days=offset)
        factor = WEEKDAY_FACTOR[day.weekday()]
        for menu in MENUS:
            quantity = round(menu["daily"] * factor * rng.uniform(0.85, 1.15))
            if quantity > 0:
                rows.append((day, menu["name"], quantity))
    return rows


def material_usage(sales: list[tuple[date, str, int]]) -> dict[str, Decimal]:
    """판매 수량 × 레시피 = 품목별 총 사용량."""
    recipe_of = {menu["name"]: menu["recipe"] for menu in MENUS}
    usage: dict[str, Decimal] = defaultdict(Decimal)
    for _, menu_name, quantity in sales:
        for product_name, per_cup in recipe_of[menu_name].items():
            usage[product_name] += Decimal(per_cup) * quantity
    return usage


# ---------------------------------------------------------------- 단계별

def _ensure_owner(db: Session, email: str, password: str, name: str, report: SeedReport):
    user = user_service.get_by_email(db, email)
    if user is None:
        user = user_service.create_user(db, UserCreate(email=email, password=password, name=name))
        report.add("계정", True)
        return user
    # 이미 있는 계정이면 비밀번호가 맞을 때만 사용 (남의 계정에 데이터를 넣지 않도록)
    if user_service.authenticate(db, email, password) is None:
        raise SeedError("이미 있는 계정인데 비밀번호가 맞지 않습니다. 데모 계정 정보를 확인해주세요.")
    report.add("계정", False)
    return user


def _ensure_store(db: Session, owner, report: SeedReport):
    store = StoreService.get_by_owner(db, owner.id)
    if store is None:
        store = StoreService.create_store(
            db, owner, StoreCreate(name=STORE_NAME, business_type="cafe", address=STORE_ADDRESS)
        )
        report.add("매장", True)
        return store
    if store.name != STORE_NAME:
        raise SeedError(
            f"이 계정에는 다른 매장('{store.name}')이 있어 데모 데이터를 넣지 않습니다. 데모 전용 계정을 사용해주세요."
        )
    report.add("매장", False)
    return store


def _ensure_suppliers(db: Session, store_id: int, report: SeedReport) -> dict[str, int]:
    existing = {s.name: s.id for s in db.query(Supplier).filter(Supplier.store_id == store_id).all()}
    for spec in SUPPLIERS:
        if spec["name"] in existing:
            report.add("거래처", False)
            continue
        supplier = SupplierService.create_supplier(db, store_id, SupplierCreate(**spec))
        existing[supplier.name] = supplier.id
        report.add("거래처", True)
    return existing


def _ensure_products(db: Session, store_id: int, supplier_ids: dict[str, int], report: SeedReport) -> dict[str, Product]:
    existing = {
        p.name: p
        for p in db.query(Product).filter(Product.store_id == store_id, Product.is_active.is_(True)).all()
    }
    for spec in PRODUCTS:
        if spec["name"] in existing:
            report.add("품목", False)
            continue
        data = ProductCreate(
            name=spec["name"],
            unit=spec["unit"],
            category=spec["category"],
            unit_price=spec["unit_price"],
            pack_size=spec["pack_size"],
            safety_stock=spec["safety_stock"],
            lead_time=spec["lead_time"],
            supplier_id=supplier_ids[spec["supplier"]],
        )
        existing[spec["name"]] = ProductService.create_product(db, store_id, data)
        report.add("품목", True)
    return existing


def _ensure_menus(db: Session, store_id: int, products: dict[str, Product], report: SeedReport) -> None:
    existing = {
        m.name for m in db.query(Menu.name).filter(Menu.store_id == store_id, Menu.is_active.is_(True)).all()
    }
    for spec in MENUS:
        if spec["name"] in existing:
            report.add("메뉴", False)
            continue
        recipe = [RecipeItemIn(product_id=products[name].id, quantity=qty) for name, qty in spec["recipe"].items()]
        MenuService.create_menu(
            db, store_id, MenuCreate(name=spec["name"], category=spec["category"], price=spec["price"], recipe=recipe)
        )
        report.add("메뉴", True)


def _seed_sales_and_stock(
    db: Session, store_id: int, products: dict[str, Product], today: date, report: SeedReport
) -> None:
    """입고 → 14일 판매 업로드(재고 차감) → 마감 실사로 현재 재고 맞추기.

    판매 기록이 하나라도 있으면 통째로 건너뛴다 (판매·재고를 두 번 넣지 않도록).
    """
    if db.query(Sale.id).filter(Sale.store_id == store_id).first():
        report.add("판매·재고", False)
        return

    sales = build_sales(today)
    usage = material_usage(sales)
    current = {
        pid: Decimal(qty)
        for pid, qty in db.query(Inventory.product_id, Inventory.quantity).filter(Inventory.store_id == store_id).all()
    }

    # 1. 입고: 14일치 사용량 + 남길 재고만큼 묶음 단위로 (판매 차감에서 재고가 모자라지 않게)
    start = today - timedelta(days=SALES_DAYS - 1)
    for spec in PRODUCTS:
        product = products[spec["name"]]
        need = usage.get(spec["name"], Decimal("0")) + spec["target"] - current.get(product.id, Decimal("0"))
        amount = _ceil_to_pack(need, spec["pack_size"])
        if amount > 0:
            InventoryService.receive_inventory(
                db, store_id,
                InventoryReceive(product_id=product.id, amount=amount, notes=f"데모: {start.isoformat()} 이전 입고분"),
            )

    # 2. 판매: 실제 업로드와 같은 CSV 경로 (sales_uploads 이력 + SALE 재고 로그)
    lines = ["판매일자,메뉴명,판매수량"] + [f"{day.isoformat()},{name},{qty}" for day, name, qty in sales]
    result = SaleService.process_csv_upload(
        db, store_id, f"demo_sales_{start:%Y%m%d}-{today:%Y%m%d}.csv", "\n".join(lines) + "\n"
    )
    if not result["saved"]:
        raise SeedError(f"판매 업로드가 저장되지 않았습니다: {result['failures'][:3]}")

    # 3. 마감 실사: 현재 재고를 target 으로 (일부는 안전재고 미만)
    for spec in PRODUCTS:
        InventoryService.stocktake(
            db, store_id,
            InventoryStocktake(product_id=products[spec["name"]].id, actual_quantity=spec["target"], notes="데모: 마감 실사"),
        )
    report.add("판매·재고", True)


def _demo_explanation(label: str) -> dict:
    """데모 초안의 근거 (#65 explanation 형식)."""
    return {"factors": [{"feature": "demo", "label": label, "effect": None}], "cold_start": False}


def _seed_drafts(db: Session, store_id: int, products: dict[str, Product], today: date, report: SeedReport) -> None:
    """발주 1건(ORDERED) + 오늘 발주 초안 1건(PENDING). 초안이 하나라도 있으면 건너뛴다."""
    if db.query(OrderDraft.id).filter(OrderDraft.store_id == store_id).first():
        report.add("발주·초안", False)
        return

    # 1. 승인된 초안 → ORDERED 발주 (입고 확인 시연용)
    ordered = OrderDraft(store_id=store_id, status="PENDING")
    ordered.items = [
        OrderDraftItem(
            product_id=products[name].id,
            suggested_quantity=qty,
            explanation=_demo_explanation("데모: 지난 발주"),
        )
        for name, qty in ORDERED_ITEMS.items()
    ]
    db.add(ordered)
    db.commit()
    OrderDraftService.approve_draft(db, store_id, ordered.id)

    # 2. 오늘 초안 (대기): 안전재고보다 적은 품목. 추천 수량 = 최근 7일 하루 평균 × (리드타임+1일) + 안전재고 - 현재 재고
    recent = [row for row in build_sales(today) if row[0] > today - timedelta(days=7)]
    daily = {name: amount / 7 for name, amount in material_usage(recent).items()}
    pending = OrderDraft(store_id=store_id, status="PENDING")
    for spec in PRODUCTS:
        if spec["target"] >= spec["safety_stock"]:
            continue
        avg = daily.get(spec["name"], Decimal("0"))
        need = avg * (spec["lead_time"] + 1) + spec["safety_stock"] - spec["target"]
        unit = _unit_label(spec["unit"])
        reason = (
            f"현재 {spec['target']:,}{unit}로 안전재고 {spec['safety_stock']:,}{unit}보다 적어요. "
            f"최근 7일 하루 평균 {avg:,.0f}{unit} 사용, 리드타임 {spec['lead_time']}일을 반영했어요."
        )
        pending.items.append(OrderDraftItem(
            product_id=products[spec["name"]].id,
            suggested_quantity=_ceil_to_pack(need, spec["pack_size"]),
            explanation=_demo_explanation(reason),
        ))
    db.add(pending)
    db.commit()
    report.add("발주·초안", True)


def seed_demo(db: Session, email: str, password: str, name: str = DEFAULT_OWNER_NAME, today: date | None = None) -> SeedReport:
    """데모 데이터를 넣는다. 이미 있는 것은 건너뛴다. 결과 요약(SeedReport)을 돌려준다."""
    today = today or today_kst()
    report = SeedReport()
    owner = _ensure_owner(db, email, password, name, report)
    store = _ensure_store(db, owner, report)
    supplier_ids = _ensure_suppliers(db, store.id, report)
    products = _ensure_products(db, store.id, supplier_ids, report)
    _ensure_menus(db, store.id, products, report)
    _seed_sales_and_stock(db, store.id, products, today, report)
    _seed_drafts(db, store.id, products, today, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="오더핏 데모 데이터 시드 (여러 번 실행해도 중복 없음)")
    parser.add_argument("--email", default=os.getenv("DEMO_EMAIL"), help="데모 계정 이메일 (기본: 환경변수 DEMO_EMAIL)")
    parser.add_argument("--password", default=os.getenv("DEMO_PASSWORD"), help="데모 계정 비밀번호 (기본: 환경변수 DEMO_PASSWORD)")
    parser.add_argument("--name", default=os.getenv("DEMO_NAME", DEFAULT_OWNER_NAME), help="사장님 이름")
    args = parser.parse_args(argv)
    if not args.email or not args.password:
        parser.error("데모 계정 이메일·비밀번호가 필요합니다. DEMO_EMAIL / DEMO_PASSWORD 환경변수나 --email / --password 로 넣어주세요.")

    from app.db.session import SessionLocal  # 실제 DB 연결은 실행할 때만

    db = SessionLocal()
    try:
        report = seed_demo(db, args.email, args.password, args.name)
    except (SeedError, ValidationError) as error:
        db.rollback()
        print(f"시드 중단: {error}", file=sys.stderr)
        return 1
    finally:
        db.close()

    print(f"데모 데이터 시드 완료 — 매장 '{STORE_NAME}', 계정 {args.email}")
    print("\n".join(report.lines()))
    return 0


if __name__ == "__main__":
    sys.exit(main())