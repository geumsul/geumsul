"""데모 데이터 시드 — 시연·프론트 확인용 베이커리 카페 매장 데이터를 한 번에 넣는다 (#74, #92).

넣는 것
- 데모 사장님 계정(기본 이름 "데모") + 매장 "오더핏 베이커리 카페"
- 거래처 5곳, 품목 13개 (음료 재료·일회용품·포장재 + 완제품 납품 베이커리·디저트)
- 메뉴 6개 = 아티제 소분류 (에스프레소 음료, 브레드, 샌드위치, 양과자, 마카롱, 홀케이크) + 평균 레시피(가정값)
- 최근 14일(오늘 포함) 메뉴 판매 — 시간대별로 만들어서 하루 합계로 업로드
  (음료·빵은 평일↑, 디저트·홀케이크는 주말↑ / 빵은 아침, 샌드위치는 점심, 디저트는 오후, 케이크는 저녁)
  sales 테이블은 하루 단위라 시간대는 DB 에 남지 않는다 → --export-sales 로 시간대별 CSV 를 따로 저장할 수 있다
- 현재 재고 — 일부 품목은 안전재고보다 적게 (홈 화면 "재고 부족"에 보임)
- 발주 1건(ORDERED, 입고 확인 시연용) + 발주 초안 1건(PENDING, 오늘 날짜)

여러 번 실행해도 된다. 이미 있는 것은 건너뛴다 (이름·존재 여부로 확인).
재고·판매는 서비스 함수(입고 → 판매 CSV 업로드 → 실사)를 거쳐서 넣으므로
inventory_logs(RECEIVE / SALE / ADJUST)와 sales_uploads 이력이 같이 남는다.
발주 초안은 만드는 서비스 함수가 없어서(AI 모듈 담당) 모델로 직접 넣고, 승인은 OrderDraftService 로 한다.

실행 (server/ 폴더에서, 계정 정보는 환경변수 또는 인자로. 코드에 적지 않는다)
    $env:DEMO_EMAIL="demo@example.com"; $env:DEMO_PASSWORD="..."; python -m scripts.seed_demo
    python -m scripts.seed_demo --email demo@example.com --password "..."
    python -m scripts.seed_demo --export-sales demo_sales_hourly.csv   # 시간대별 판매 CSV 만 저장 (DB 안 씀)
예전 데모 계정(매장 "오더핏 커피 본점")에는 새 구성을 넣지 않고 멈춘다 → 새 이메일로 실행하면 새 구성으로 들어간다.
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

STORE_NAME = "오더핏 베이커리 카페"
STORE_ADDRESS = "서울특별시 마포구 양화로 45"
DEFAULT_OWNER_NAME = "데모"  # 화면이 이름 뒤에 "님"을 붙이므로 "데모 사장님"이면 "데모 사장님님"이 된다 (#92)
LEGACY_STORE_NAMES = ("오더핏 커피 본점",)  # 예전 데모 구성(커피 메뉴 8개). 이 계정에는 새 구성을 섞지 않는다

SALES_DAYS = 14
RANDOM_SEED = 74  # 판매량 변동을 매번 똑같이 만들기 위한 고정값 (#74)

# 요일별 판매 배수 (월~일). 기본값 = 서울시 상권분석 추정매출 커피-음료 요일 가중치 (#33, #96 EDA)
# → 평일(특히 금요일)↑, 일요일↓. 메뉴마다 다르면 MENUS 의 "weekday" 로 덮어쓴다
WEEKDAY_FACTOR = (1.01, 1.06, 1.07, 1.08, 1.11, 0.91, 0.76)
_WEEKEND_DESSERT = (0.9, 0.9, 0.95, 1.0, 1.15, 1.3, 1.1)   # 마카롱·양과자: 주말 선물·간식 수요 (가정)
_WEEKEND_CAKE = (0.6, 0.6, 0.7, 0.8, 1.3, 1.8, 1.5)        # 홀케이크: 금~일 기념일 수요 (가정)

# 영업시간 08~21시 (14개 시간대). 시간대별 판매 비중 (가정, 아티제 샘플의 시간대 컬럼 형식 참고)
HOURS = tuple(range(8, 22))
_HOURLY = {
    #               8   9  10  11  12  13  14  15  16  17  18  19  20  21
    "morning":    (10, 12, 9, 6, 5, 4, 4, 5, 4, 4, 3, 2, 1, 1),        # 브레드: 아침 식사
    "coffee":     (8, 10, 7, 5, 9, 10, 6, 7, 6, 5, 4, 3, 2, 1),       # 음료: 출근·점심 직후·오후
    "lunch":      (5, 6, 4, 9, 14, 12, 4, 3, 2, 3, 3, 2, 1, 1),       # 샌드위치: 점심
    "afternoon":  (1, 2, 3, 3, 4, 6, 9, 11, 10, 7, 5, 4, 3, 2),       # 디저트: 오후 간식
    "evening":    (1, 1, 1, 1, 2, 3, 4, 5, 7, 10, 12, 10, 6, 3),      # 홀케이크: 퇴근길
}

SUPPLIERS = [
    {"name": "빈스로스터리", "contact_info": "02-334-1201", "order_deadline": "17:00"},
    {"name": "서울우유 마포대리점", "contact_info": "02-715-3300", "order_deadline": "20:00"},
    {"name": "카페마트", "contact_info": "1588-7740", "order_deadline": "15:00"},
    {"name": "오븐하우스 베이커리", "contact_info": "02-332-8810", "order_deadline": "21:00"},  # 빵·양과자·샌드위치 매일 아침 납품
    {"name": "달콤 디저트공방", "contact_info": "02-6012-4470", "order_deadline": "18:00"},    # 마카롱·홀케이크
]

# 매장에서 직접 굽지 않고 완제품을 납품받는 카페 기준 (밀가루·버터 대신 완제품 품목)
# target = 시드가 끝났을 때 현재 재고. target < safety_stock 이면 홈에서 "재고 부족"으로 보인다
PRODUCTS = [
    # ---- 음료 재료 ----
    {"name": "원두 (하우스 블렌드)", "unit": "g", "category": "bean", "pack_size": 1000, "unit_price": 28000,
     "safety_stock": 3000, "lead_time": 2, "supplier": "빈스로스터리", "target": 2400},
    {"name": "우유", "unit": "ml", "category": "dairy", "pack_size": 1000, "unit_price": 2900,
     "safety_stock": 10000, "lead_time": 1, "supplier": "서울우유 마포대리점", "target": 7000},
    {"name": "얼음", "unit": "g", "category": "etc", "pack_size": 3000, "unit_price": 4000,
     "safety_stock": 6000, "lead_time": 1, "supplier": "카페마트", "target": 9000},
    # ---- 일회용품·포장 ----
    {"name": "테이크아웃 컵 16oz", "unit": "ea", "category": "supply", "pack_size": 1000, "unit_price": 65000,
     "safety_stock": 300, "lead_time": 2, "supplier": "카페마트", "target": 180},
    {"name": "컵 뚜껑", "unit": "ea", "category": "supply", "pack_size": 1000, "unit_price": 30000,
     "safety_stock": 300, "lead_time": 2, "supplier": "카페마트", "target": 900},
    {"name": "빨대", "unit": "ea", "category": "supply", "pack_size": 500, "unit_price": 9000,
     "safety_stock": 200, "lead_time": 2, "supplier": "카페마트", "target": 640},
    {"name": "베이커리 포장 봉투", "unit": "ea", "category": "supply", "pack_size": 500, "unit_price": 15000,
     "safety_stock": 100, "lead_time": 2, "supplier": "카페마트", "target": 260},
    {"name": "케이크 상자", "unit": "ea", "category": "supply", "pack_size": 50, "unit_price": 25000,
     "safety_stock": 10, "lead_time": 2, "supplier": "카페마트", "target": 30},
    # ---- 완제품 납품 (베이커리·디저트) ----
    {"name": "브레드 (완제품)", "unit": "ea", "category": "bakery", "pack_size": 10, "unit_price": 22000,
     "safety_stock": 20, "lead_time": 1, "supplier": "오븐하우스 베이커리", "target": 12},
    {"name": "양과자 (완제품)", "unit": "ea", "category": "bakery", "pack_size": 20, "unit_price": 24000,
     "safety_stock": 20, "lead_time": 1, "supplier": "오븐하우스 베이커리", "target": 30},
    {"name": "샌드위치 (완제품)", "unit": "ea", "category": "bakery", "pack_size": 10, "unit_price": 35000,
     "safety_stock": 10, "lead_time": 1, "supplier": "오븐하우스 베이커리", "target": 6},
    {"name": "마카롱 (완제품)", "unit": "ea", "category": "bakery", "pack_size": 20, "unit_price": 30000,
     "safety_stock": 15, "lead_time": 2, "supplier": "달콤 디저트공방", "target": 24},
    {"name": "홀케이크 (완제품)", "unit": "ea", "category": "bakery", "pack_size": 1, "unit_price": 25000,
     "safety_stock": 2, "lead_time": 2, "supplier": "달콤 디저트공방", "target": 3},
]

# 메뉴 = 아티제 소분류 (Extra·행사용 제외). 소분류 1개를 "평균 메뉴" 1개로 본다
#   daily  = 평일 기준 하루 평균 판매 수량 (가정)
#   recipe = {품목명: 1개 팔 때 드는 평균량} — 아래 비율은 모두 가정값 (실데이터로 바꿀 대상)
#     에스프레소 음료: 원두 18g(샷 2), 우유 120ml(라떼류 60% × 200ml), 얼음 75g(ICE 50% × 150g),
#                      컵·뚜껑 1개(매장 머그 사용분은 무시), 빨대 0.5개(ICE 50%)
#     베이커리·디저트: 완제품 1개 + 포장재(포장 비율: 브레드 60%, 샌드위치 50%, 양과자 50%, 마카롱 30%)
#     홀케이크: 완제품 1개 + 케이크 상자 1개
MENUS = [
    {"name": "에스프레소 음료", "category": "음료", "price": 5500, "daily": 110, "hourly": "coffee",
     "recipe": {"원두 (하우스 블렌드)": 18, "우유": 120, "얼음": 75, "테이크아웃 컵 16oz": 1, "컵 뚜껑": 1, "빨대": 0.5}},
    {"name": "브레드", "category": "베이커리", "price": 4500, "daily": 30, "hourly": "morning",
     "recipe": {"브레드 (완제품)": 1, "베이커리 포장 봉투": 0.6}},
    {"name": "샌드위치", "category": "베이커리", "price": 7500, "daily": 18, "hourly": "lunch",
     "recipe": {"샌드위치 (완제품)": 1, "베이커리 포장 봉투": 0.5}},
    {"name": "양과자", "category": "디저트", "price": 3000, "daily": 22, "hourly": "afternoon", "weekday": _WEEKEND_DESSERT,
     "recipe": {"양과자 (완제품)": 1, "베이커리 포장 봉투": 0.5}},
    {"name": "마카롱", "category": "디저트", "price": 2800, "daily": 16, "hourly": "afternoon", "weekday": _WEEKEND_DESSERT,
     "recipe": {"마카롱 (완제품)": 1, "베이커리 포장 봉투": 0.3}},
    {"name": "홀케이크", "category": "디저트", "price": 38000, "daily": 3, "hourly": "evening", "weekday": _WEEKEND_CAKE,
     "recipe": {"홀케이크 (완제품)": 1, "케이크 상자": 1}},
]

# 승인해서 ORDERED 발주로 만들 품목 (입고 확인 시연용) {품목명: 수량}
ORDERED_ITEMS = {"컵 뚜껑": 1000, "빨대": 500, "베이커리 포장 봉투": 500}


def weekday_factor(menu: dict, weekday: int) -> float:
    """메뉴의 요일 배수 (월=0). 메뉴에 "weekday" 가 없으면 기본 WEEKDAY_FACTOR."""
    return menu.get("weekday", WEEKDAY_FACTOR)[weekday]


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


def build_hourly_sales(today: date, menus: list[dict] = MENUS) -> list[tuple[date, int, str, int]]:
    """최근 14일(오늘 포함) 시간대 × 메뉴별 판매 수량 (날짜, 시, 메뉴명, 수량).

    하루 수량 = 평일 평균 × 요일 배수 × 변동(±15%), 그걸 시간대 비중대로 나눈다.
    RANDOM_SEED 고정이라 같은 날짜면 결과가 같다.
    """
    rng = random.Random(RANDOM_SEED)
    start = today - timedelta(days=SALES_DAYS - 1)
    rows = []
    for offset in range(SALES_DAYS):
        day = start + timedelta(days=offset)
        for menu in menus:
            total = round(menu["daily"] * weekday_factor(menu, day.weekday()) * rng.uniform(0.85, 1.15))
            per_hour = defaultdict(int)
            for hour in rng.choices(HOURS, weights=_HOURLY[menu["hourly"]], k=total):
                per_hour[hour] += 1
            rows.extend((day, hour, menu["name"], per_hour[hour]) for hour in HOURS if per_hour[hour])
    return rows


def build_sales(today: date, menus: list[dict] = MENUS) -> list[tuple[date, str, int]]:
    """하루 × 메뉴별 판매 수량 (시간대별 판매의 합)."""
    daily: dict[tuple[date, str], int] = defaultdict(int)
    for day, _, name, quantity in build_hourly_sales(today, menus):
        daily[(day, name)] += quantity
    return [(day, name, quantity) for (day, name), quantity in daily.items()]


def hourly_sales_csv(today: date, menus: list[dict] = MENUS) -> str:
    """시간대별 판매 CSV (판매 업로드 형식 + 판매시간 컬럼. 서버 업로드는 판매시간을 무시하고 하루로 합친다)."""
    lines = ["판매일자,판매시간,메뉴명,판매수량"]
    lines += [f"{day.isoformat()},{hour:02d}:00,{name},{qty}" for day, hour, name, qty in build_hourly_sales(today, menus)]
    return "\n".join(lines) + "\n"


def material_usage(sales: list[tuple[date, str, int]], menus: list[dict] = MENUS) -> dict[str, Decimal]:
    """판매 수량 × 레시피 = 품목별 총 사용량."""
    recipe_of = {menu["name"]: menu["recipe"] for menu in menus}
    usage: dict[str, Decimal] = defaultdict(Decimal)
    for _, menu_name, quantity in sales:
        for product_name, per_unit in recipe_of[menu_name].items():
            usage[product_name] += Decimal(str(per_unit)) * quantity  # 0.5 같은 소수도 정확하게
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


def _ensure_store(db: Session, owner, report: SeedReport, store_name: str = STORE_NAME, address: str = STORE_ADDRESS):
    store = StoreService.get_by_owner(db, owner.id)
    if store is None:
        store = StoreService.create_store(
            db, owner, StoreCreate(name=store_name, business_type="cafe", address=address)
        )
        report.add("매장", True)
        return store
    if store.name in LEGACY_STORE_NAMES:
        raise SeedError(
            f"예전 데모 구성('{store.name}') 계정이라 그대로 둡니다. 새 구성은 새 이메일로 실행해주세요."
        )
    if store.name != store_name:
        raise SeedError(
            f"이 계정에는 다른 매장('{store.name}')이 있어 데모 데이터를 넣지 않습니다. 데모 전용 계정을 사용해주세요."
        )
    report.add("매장", False)
    return store


def _ensure_suppliers(db: Session, store_id: int, report: SeedReport, suppliers: list[dict] = SUPPLIERS) -> dict[str, int]:
    existing = {s.name: s.id for s in db.query(Supplier).filter(Supplier.store_id == store_id).all()}
    for spec in suppliers:
        if spec["name"] in existing:
            report.add("거래처", False)
            continue
        supplier = SupplierService.create_supplier(db, store_id, SupplierCreate(**spec))
        existing[supplier.name] = supplier.id
        report.add("거래처", True)
    return existing


def _ensure_products(
    db: Session, store_id: int, supplier_ids: dict[str, int], report: SeedReport, product_specs: list[dict] = PRODUCTS
) -> dict[str, Product]:
    existing = {
        p.name: p
        for p in db.query(Product).filter(Product.store_id == store_id, Product.is_active.is_(True)).all()
    }
    for spec in product_specs:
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


def _ensure_menus(
    db: Session, store_id: int, products: dict[str, Product], report: SeedReport, menus: list[dict] = MENUS
) -> None:
    existing = {
        m.name for m in db.query(Menu.name).filter(Menu.store_id == store_id, Menu.is_active.is_(True)).all()
    }
    for spec in menus:
        if spec["name"] in existing:
            report.add("메뉴", False)
            continue
        recipe = [RecipeItemIn(product_id=products[name].id, quantity=str(qty)) for name, qty in spec["recipe"].items()]
        MenuService.create_menu(
            db, store_id, MenuCreate(name=spec["name"], category=spec["category"], price=spec["price"], recipe=recipe)
        )
        report.add("메뉴", True)


def _seed_sales_and_stock(
    db: Session, store_id: int, products: dict[str, Product], today: date, report: SeedReport,
    product_specs: list[dict] = PRODUCTS, menus: list[dict] = MENUS,
) -> None:
    """입고 → 14일 판매 업로드(재고 차감) → 마감 실사로 현재 재고 맞추기.

    판매 기록이 하나라도 있으면 통째로 건너뛴다 (판매·재고를 두 번 넣지 않도록).
    """
    if db.query(Sale.id).filter(Sale.store_id == store_id).first():
        report.add("판매·재고", False)
        return

    sales = build_sales(today, menus)
    usage = material_usage(sales, menus)
    current = {
        pid: Decimal(qty)
        for pid, qty in db.query(Inventory.product_id, Inventory.quantity).filter(Inventory.store_id == store_id).all()
    }

    # 1. 입고: 14일치 사용량 + 남길 재고만큼 묶음 단위로 (판매 차감에서 재고가 모자라지 않게)
    start = today - timedelta(days=SALES_DAYS - 1)
    for spec in product_specs:
        product = products[spec["name"]]
        need = usage.get(spec["name"], Decimal("0")) + spec["target"] - current.get(product.id, Decimal("0"))
        amount = _ceil_to_pack(need, spec["pack_size"])
        if amount > 0:
            InventoryService.receive_inventory(
                db, store_id,
                InventoryReceive(product_id=product.id, amount=amount, notes=f"데모: {start.isoformat()} 이전 입고분"),
            )

    # 2. 판매: 실제 업로드와 같은 CSV 경로 (sales_uploads 이력 + SALE 재고 로그)
    #    시간대별 CSV 를 그대로 올린다 → 서버가 (메뉴, 날짜)로 합쳐서 저장 (판매시간 컬럼은 무시)
    result = SaleService.process_csv_upload(
        db, store_id, f"demo_sales_{start:%Y%m%d}-{today:%Y%m%d}.csv", hourly_sales_csv(today, menus)
    )
    if not result["saved"]:
        raise SeedError(f"판매 업로드가 저장되지 않았습니다: {result['failures'][:3]}")

    # 3. 마감 실사: 현재 재고를 target 으로 (일부는 안전재고 미만)
    for spec in product_specs:
        InventoryService.stocktake(
            db, store_id,
            InventoryStocktake(product_id=products[spec["name"]].id, actual_quantity=spec["target"], notes="데모: 마감 실사"),
        )
    report.add("판매·재고", True)


def _demo_explanation(label: str) -> dict:
    """데모 초안의 근거 (#65 explanation 형식)."""
    return {"factors": [{"feature": "demo", "label": label, "effect": None}], "cold_start": False}


def _seed_drafts(
    db: Session, store_id: int, products: dict[str, Product], today: date, report: SeedReport,
    product_specs: list[dict] = PRODUCTS, menus: list[dict] = MENUS,
) -> None:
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
    recent = [row for row in build_sales(today, menus) if row[0] > today - timedelta(days=7)]
    daily = {name: amount / 7 for name, amount in material_usage(recent, menus).items()}
    pending = OrderDraft(store_id=store_id, status="PENDING")
    for spec in product_specs:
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


def seed_demo(
    db: Session, email: str, password: str, name: str = DEFAULT_OWNER_NAME, today: date | None = None, *,
    store_name: str = STORE_NAME, address: str = STORE_ADDRESS,
    suppliers: list[dict] = SUPPLIERS, product_specs: list[dict] = PRODUCTS, menus: list[dict] = MENUS,
) -> SeedReport:
    """데모 데이터를 넣는다. 이미 있는 것은 건너뛴다. 결과 요약(SeedReport)을 돌려준다.

    store_name·suppliers·product_specs·menus 는 샘플 계정 여러 개(seed_bulk.py, #195)에서 이름을 바꿔 넣을 때만 쓴다.
    """
    today = today or today_kst()
    report = SeedReport()
    owner = _ensure_owner(db, email, password, name, report)
    store = _ensure_store(db, owner, report, store_name, address)
    supplier_ids = _ensure_suppliers(db, store.id, report, suppliers)
    products = _ensure_products(db, store.id, supplier_ids, report, product_specs)
    _ensure_menus(db, store.id, products, report, menus)
    _seed_sales_and_stock(db, store.id, products, today, report, product_specs, menus)
    _seed_drafts(db, store.id, products, today, report, product_specs, menus)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="오더핏 데모 데이터 시드 (여러 번 실행해도 중복 없음)")
    parser.add_argument("--email", default=os.getenv("DEMO_EMAIL"), help="데모 계정 이메일 (기본: 환경변수 DEMO_EMAIL)")
    parser.add_argument("--password", default=os.getenv("DEMO_PASSWORD"), help="데모 계정 비밀번호 (기본: 환경변수 DEMO_PASSWORD)")
    parser.add_argument("--name", default=os.getenv("DEMO_NAME", DEFAULT_OWNER_NAME), help="사장님 이름 (기본: 데모)")
    parser.add_argument("--export-sales", metavar="PATH", help="DB 에 넣지 않고 시간대별 판매 CSV 만 저장")
    args = parser.parse_args(argv)
    if args.export_sales:
        with open(args.export_sales, "w", encoding="utf-8-sig", newline="") as f:  # 엑셀에서 한글이 깨지지 않게 BOM
            f.write(hourly_sales_csv(today_kst()))
        print(f"시간대별 판매 CSV 저장: {args.export_sales} (최근 {SALES_DAYS}일)")
        return 0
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