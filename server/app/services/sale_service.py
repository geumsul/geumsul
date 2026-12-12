"""판매 업로드 — 메뉴 판매 CSV 를 저장하고, 레시피대로 재료 재고를 차감한다.

흐름
1. CSV 전체 검증 (형식, 없는 메뉴). 잘못된 줄이 1개라도 있으면 아무것도 저장하지 않는다.
2. 같은 (메뉴, 날짜) 는 합산
3. 재료 소진량 = (이번 판매 수량 - 이미 저장된 판매 수량) × 레시피 1개당 사용량
   → 같은 파일을 다시 올려도 두 번 차감되지 않고, 수량을 고쳐 올리면 차이만큼만 반영된다.
4. 기록상 재고보다 많이 쓰는 재료가 있어도 판매는 저장한다 (#185, 판매는 이미 일어난 일)
   → 그 재료는 재고를 0으로 맞추고 inventory_logs 메모에 "판매 차감(재고 부족)", 응답 warnings 로 알려준다
5. 판매 저장 + 재고 차감 + inventory_logs 기록 + 업로드 이력(sales_uploads)을 한 번에 commit (실패하면 전부 취소)

잘못된 줄이 있어 저장하지 않은 업로드도 이력(saved=false)은 남긴다. (#54)

엑셀(.xlsx, #173): 첫 시트를 CSV 텍스트로 바꾼 뒤 위와 같은 흐름으로 처리한다 (줄 번호 = 시트 행 번호).
열 지정(#173): 날짜·메뉴명·수량 열 이름을 직접 받을 수 있고, 지정하지 않은 열은 COLUMN_ALIASES 로 자동으로 찾는다.
"""
import csv
import io
import zipfile
from collections import defaultdict
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from fastapi import HTTPException, status
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.models.inventory import Inventory
from app.models.menu import Menu, MenuRecipe
from app.models.menu_alias import alias_key
from app.models.product import Product
from app.models.sale import Sale
from app.models.sales_upload import SalesUpload
from app.models.store import Store
from app.schemas.common import format_quantity
from app.services.inventory_service import InventoryService
from app.services.menu_alias_service import MenuAliasService

# CSV 헤더 → 내부 이름. 영문 / 한글(엑셀·POS) 헤더를 모두 받는다.
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "sale_date": ("sale_date", "판매일자", "판매일"),
    "menu_name": ("menu_name", "메뉴명", "메뉴"),
    "quantity": ("quantity", "판매수량", "수량"),
    "revenue": ("revenue", "판매금액", "매출"),
}
REQUIRED_FIELDS = ("sale_date", "menu_name", "quantity")  # revenue 는 없으면 메뉴 가격 × 수량
FIELD_LABELS = {"sale_date": "판매일자", "menu_name": "메뉴명", "quantity": "판매수량"}  # 열 지정 오류 메시지용
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d")

SUPPORTED_EXTENSIONS = (".csv", ".xlsx")
PREVIEW_ROWS = 5  # 미리보기로 보여줄 데이터 줄 수

MAX_ERRORS_IN_RESPONSE = 100
MAX_FILE_NAME_LENGTH = 255
SALE_CHANGE_TYPE = "SALE"  # inventory_logs.change_type

# 수량 컬럼 numeric(12,3) 범위: 소수 셋째 자리까지, 정수부 9자리
QUANTITY_STEP = Decimal("0.001")
QUANTITY_LIMIT = Decimal("1000000000")


def _parse_date(value: str) -> date:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"날짜 형식 오류: {value}")


def _round_quantity(value: Decimal) -> Decimal:
    return value.quantize(QUANTITY_STEP, rounding=ROUND_HALF_UP)


def _date_range_text(dates: list[date]) -> str:
    start, end = min(dates), max(dates)
    return start.isoformat() if start == end else f"{start.isoformat()}~{end.isoformat()}"


def _failure(line_no: int, content: str, reason: str, hint: str) -> dict:
    return {"row": line_no, "content": content, "reason": reason, "hint": hint}


def _clean_file_name(file_name: str | None) -> str:
    """경로가 붙어 오면 파일 이름만 남기고 길이를 자른다."""
    name = (file_name or "").replace("\\", "/").split("/")[-1].strip() or "sales.csv"
    return name[:MAX_FILE_NAME_LENGTH]


def _xlsx_cell_text(value) -> str:
    """엑셀 셀 값 → CSV 칸 문자열. 날짜 셀은 YYYY-MM-DD, 42.0 같은 정수는 42."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()  # 판매일자 칸에 시각이 붙어 있어도 날짜만 쓴다
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    # 칸 안 줄바꿈은 공백으로 (CSV 한 줄 = 시트 한 행을 유지해야 실패 줄 번호가 맞음)
    return str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")


def _unmatched_list(unmatched: dict[str, dict]) -> list[dict]:
    """미매칭 메뉴 이름 → [{name, rows, quantity}] (파일에 처음 나온 순서). 줄 번호는 이름마다 최대 100개."""
    return [
        {"name": name, "rows": info["rows"][:MAX_ERRORS_IN_RESPONSE], "quantity": info["quantity"]}
        for name, info in unmatched.items()
    ]


def _upload_result(
    upload: SalesUpload,
    message: str,
    created: int,
    updated: int,
    failures: list[dict],
    unmatched: list[dict] | None = None,
    warnings: list[dict] | None = None,
) -> dict:
    return {
        "unmatched": unmatched or [],
        "warnings": warnings or [],
        "id": upload.id,
        "file_name": upload.file_name,
        "uploaded_at": upload.uploaded_at,
        "saved": upload.saved,
        "total": upload.total,
        "success": upload.success,
        "failed": upload.failed,
        "message": message,
        "created": created,
        "updated": updated,
        "failures": failures[:MAX_ERRORS_IN_RESPONSE],
    }


class SaleService:
    @staticmethod
    def decode_csv(content: bytes) -> str:
        """엑셀 저장(UTF-8 BOM)과 한국 POS기(CP949/EUC-KR)를 모두 지원한다."""
        for encoding in ("utf-8-sig", "cp949"):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="파일 인코딩을 읽을 수 없습니다. UTF-8 또는 CP949(EUC-KR)로 저장해주세요.",
        )

    @staticmethod
    def xlsx_to_csv(content: bytes) -> tuple[str, str]:
        """엑셀 첫 시트 → (CSV 텍스트, 시트 이름). 1행 = 헤더, CSV 줄 번호 = 시트 행 번호."""
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except (zipfile.BadZipFile, InvalidFileException, KeyError, ValueError, OSError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="엑셀 파일을 읽을 수 없습니다. .xlsx 형식으로 저장했는지 확인해주세요.",
            )
        try:
            sheet = workbook.worksheets[0]
            out = io.StringIO()
            writer = csv.writer(out, lineterminator="\n")
            for values in sheet.iter_rows(min_row=1, values_only=True):
                writer.writerow([_xlsx_cell_text(v) for v in values])
            return out.getvalue(), sheet.title
        finally:
            workbook.close()

    @staticmethod
    def read_upload_file(file_name: str | None, content: bytes) -> tuple[str, str | None]:
        """업로드 파일 → (CSV 텍스트, 시트 이름). CSV 는 시트 이름 None. 지원하지 않는 형식은 400."""
        name = (file_name or "").lower()
        if name.endswith(".csv"):
            return SaleService.decode_csv(content), None
        if name.endswith(".xlsx"):
            return SaleService.xlsx_to_csv(content)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV 또는 엑셀(.xlsx) 파일만 업로드 가능합니다.",
        )

    @staticmethod
    def column_overrides(date_column: str | None, menu_column: str | None, quantity_column: str | None) -> dict[str, str]:
        """업로드 폼의 열 지정 → {내부 이름: 열 이름}. 비어 있는 값은 지정 안 한 것으로 본다."""
        given = {"sale_date": date_column, "menu_name": menu_column, "quantity": quantity_column}
        return {field: name.strip() for field, name in given.items() if name and name.strip()}

    @staticmethod
    def _auto_columns(headers: set[str], taken: set[str] | None = None) -> dict[str, str]:
        """COLUMN_ALIASES 로 찾은 {내부 이름: 헤더}. taken 에 있는 열(직접 지정한 열)은 다시 고르지 않는다."""
        taken = taken or set()
        found_of: dict[str, str] = {}
        for field, aliases in COLUMN_ALIASES.items():
            found = next((a for a in aliases if a in headers and a not in taken), None)
            if found:
                found_of[field] = found
        return found_of

    @staticmethod
    def _map_columns(fieldnames: list[str] | None, overrides: dict[str, str] | None = None) -> dict[str, str]:
        """{내부 이름: 실제 CSV 헤더} 를 돌려준다.

        overrides(직접 지정한 열)가 먼저, 나머지는 자동. 지정한 열이 없거나 같은 열을 두 번 지정하면 400,
        필수 컬럼을 못 찾으면 400.
        """
        if not fieldnames:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="빈 CSV 파일입니다.")
        headers = {h.strip() for h in fieldnames if h}

        overrides = overrides or {}
        not_found = [f"{FIELD_LABELS[f]}({name})" for f, name in overrides.items() if name not in headers]
        if not_found:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"지정한 열이 파일에 없습니다: {', '.join(not_found)}",
            )
        chosen = list(overrides.values())
        duplicated = sorted({name for name in chosen if chosen.count(name) > 1})
        if duplicated:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"같은 열을 두 항목에 지정했습니다: {', '.join(duplicated)}",
            )

        column_of = dict(overrides)
        for field, found in SaleService._auto_columns(headers, set(chosen)).items():
            column_of.setdefault(field, found)

        missing = [f for f in REQUIRED_FIELDS if f not in column_of]
        if missing:
            names = ", ".join(f"{f}({COLUMN_ALIASES[f][1]})" for f in missing)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"필수 컬럼이 없습니다: {names}",
            )
        return column_of

    @staticmethod
    def preview(file_name: str | None, file_content: str, sheet_name: str | None) -> dict:
        """열 이름 + 앞 PREVIEW_ROWS 줄 + 자동 추천 열. 저장하지 않는다 (#173)."""
        rows = csv.reader(io.StringIO(file_content))
        header = next(rows, None)
        columns = [h.strip() for h in header] if header else []
        if not any(columns):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="빈 파일입니다. 첫 줄에 열 이름이 있어야 합니다.")

        sample: list[list[str]] = []
        total_rows = 0
        for raw in rows:
            cells = [c.strip() for c in raw]
            if not any(cells):  # 업로드와 똑같이 빈 줄은 세지 않음
                continue
            total_rows += 1
            if len(sample) < PREVIEW_ROWS:
                sample.append((cells + [""] * len(columns))[: len(columns)])  # 열 개수에 맞춤

        auto = SaleService._auto_columns({c for c in columns if c})
        return {
            "file_name": _clean_file_name(file_name),
            "sheet_name": sheet_name,
            "columns": columns,
            "rows": sample,
            "total_rows": total_rows,
            "suggested": {
                "date_column": auto.get("sale_date"),
                "menu_column": auto.get("menu_name"),
                "quantity_column": auto.get("quantity"),
            },
        }

    @staticmethod
    def process_csv_upload(
        db: Session,
        store_id: int,
        file_name: str | None,
        file_content: str,
        columns: dict[str, str] | None = None,
    ) -> dict:
        """columns: 직접 지정한 열 {내부 이름: 열 이름} (#173). 없으면 전부 자동."""
        file_name = _clean_file_name(file_name)
        reader = csv.DictReader(io.StringIO(file_content))
        column_of = SaleService._map_columns(reader.fieldnames, columns)

        # 내 매장의 판매 중인 메뉴를 이름으로 한 번에 가져온다 (줄마다 DB 조회 X)
        menus = (
            db.query(Menu)
            .options(selectinload(Menu.recipe))
            .filter(Menu.store_id == store_id, Menu.is_active.is_(True))
            .all()
        )
        menu_by_name: dict[str, Menu] = {m.name: m for m in menus}
        menu_by_id: dict[int, Menu] = {m.id: m for m in menus}
        # POS 메뉴 이름(별칭) → 메뉴 id (#174). 메뉴명이 정확히 일치하지 않을 때만 쓴다
        alias_menu_id: dict[str, int] = {
            key: menu.id for key, menu in MenuAliasService.active_alias_map(db, store_id).items()
        }

        # ---------- 1. 줄 단위 검증 + 같은 (메뉴, 날짜) 합산 ----------
        aggregated: dict[tuple[int, date], dict[str, Decimal | int]] = {}
        errors: list[dict] = []  # 잘못된 줄 (row, content, reason, hint)
        unmatched: dict[str, dict] = {}  # 못 찾은 메뉴 이름 → {rows: [줄 번호], quantity: 합} (#174)
        total_rows = 0

        for raw in reader:
            line_no = reader.line_num  # 실제 파일 줄 번호 (1행은 헤더)
            row = {}
            for key, value in raw.items():
                if key is None:  # 헤더보다 칸이 많은 줄의 남는 값은 무시
                    continue
                row[key.strip()] = (value or "").strip()
            content = ",".join(row.values())  # 실패 시 보여줄 원래 줄 내용

            if not any(row.values()):  # 완전히 빈 줄은 건너뜀 (실패로 세지 않음)
                continue
            total_rows += 1

            menu_name = row.get(column_of["menu_name"], "")
            if not menu_name:
                errors.append(_failure(line_no, content, "메뉴 이름이 비어 있습니다.", "메뉴명 칸을 채워주세요."))
                continue

            revenue_text = row.get(column_of["revenue"], "") if "revenue" in column_of else ""
            try:
                sale_date = _parse_date(row.get(column_of["sale_date"], ""))
                quantity = Decimal(row.get(column_of["quantity"], ""))
                revenue = int(revenue_text.replace(",", "")) if revenue_text else None
            # Decimal("abc") 는 ValueError 가 아니라 InvalidOperation 을 낸다
            except (ValueError, InvalidOperation):
                errors.append(_failure(
                    line_no,
                    content,
                    "형식이 잘못되었습니다.",
                    "판매일자는 2026-11-30, 판매수량은 숫자, 판매금액은 정수(쉼표 가능)로 입력해주세요.",
                ))
                continue

            # NaN·Infinity, 범위 초과, 소수 넷째 자리 이상은 DB 에 그대로 넣을 수 없으므로 실패 처리
            if (
                not quantity.is_finite()
                or abs(quantity) >= QUANTITY_LIMIT
                or quantity != quantity.quantize(QUANTITY_STEP)
            ):
                errors.append(_failure(
                    line_no, content, "판매수량 범위를 벗어났습니다.", "소수 셋째 자리까지, 10억 미만으로 입력해주세요."
                ))
                continue

            if quantity < 0 or (revenue is not None and revenue < 0):
                errors.append(_failure(
                    line_no, content, "판매수량이나 판매금액이 음수입니다.", "0 이상으로 입력해주세요."
                ))
                continue

            # 메뉴명 정확히 일치 → 별칭(앞뒤 공백·대소문자 무시) 일치 순서
            menu = menu_by_name.get(menu_name)
            if not menu and alias_key(menu_name) in alias_menu_id:
                menu = menu_by_id.get(alias_menu_id[alias_key(menu_name)])
            if not menu:
                errors.append(_failure(
                    line_no,
                    content,
                    f"등록되지 않은 메뉴입니다. (메뉴명={menu_name})",
                    "메뉴를 등록하거나 위 '메뉴 이름 연결'에서 내 메뉴와 연결해주세요.",
                ))
                info = unmatched.setdefault(menu_name, {"rows": [], "quantity": Decimal("0")})
                info["rows"].append(line_no)
                info["quantity"] += quantity
                continue

            # 판매금액이 비어 있으면 메뉴 가격 × 수량 (가격도 없으면 0)
            if revenue is None:
                revenue = int((Decimal(menu.price or 0) * quantity).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

            key = (menu.id, sale_date)
            if key not in aggregated:
                aggregated[key] = {"quantity": Decimal("0"), "revenue": 0}
            aggregated[key]["quantity"] += quantity
            aggregated[key]["revenue"] += revenue

        # 잘못된 줄이 하나라도 있으면 판매도 재고도 하나도 바꾸지 않는다 (이력만 남김)
        if errors:
            upload = SalesUpload(
                store_id=store_id,
                file_name=file_name,
                saved=False,
                total=total_rows,
                success=0,
                failed=len(errors),
            )
            db.add(upload)
            db.commit()
            db.refresh(upload)
            return _upload_result(
                upload,
                "잘못된 줄이 있어 아무것도 저장하지 않았습니다. 고친 뒤 파일 전체를 다시 올려주세요.",
                0,
                0,
                errors,
                _unmatched_list(unmatched),
            )

        # ---------- 2. 기존 판매와 비교해서 재료 소진량 계산 ----------
        existing_by_key: dict[tuple[int, date], Sale] = {}
        usage: dict[int, Decimal] = defaultdict(Decimal)  # product_id → 이번에 줄어들 양 (음수면 늘어남)

        for (menu_id, sale_date), data in aggregated.items():
            existing = (
                db.query(Sale)
                .filter(
                    Sale.store_id == store_id,
                    Sale.menu_id == menu_id,
                    Sale.sale_date == sale_date,
                )
                .first()
            )
            if existing:
                existing_by_key[(menu_id, sale_date)] = existing
            old_quantity = Decimal(existing.quantity) if existing else Decimal("0")
            delta = data["quantity"] - old_quantity  # 재업로드면 0, 수정이면 차이만큼

            if delta == 0:
                continue
            for item in menu_by_id[menu_id].recipe:
                usage[item.product_id] += delta * Decimal(item.quantity)

        usage = {pid: _round_quantity(amount) for pid, amount in usage.items() if _round_quantity(amount) != 0}

        # ---------- 3. 재고 부족 확인 (#185: 판매는 저장하고 경고만) ----------
        # 판매는 이미 일어난 일이라 버리지 않는다. 기록상 재고가 모자란 재료는 4단계에서 0으로 맞춘다
        warnings: list[dict] = []
        if usage:
            products = {
                p.id: p
                for p in db.query(Product).filter(Product.store_id == store_id, Product.id.in_(list(usage.keys()))).all()
            }
            current = {
                pid: Decimal(qty)
                for pid, qty in db.query(Inventory.product_id, Inventory.quantity)
                .filter(Inventory.store_id == store_id, Inventory.product_id.in_(list(usage.keys())))
                .all()
            }
            for pid, amount in usage.items():
                recorded = current.get(pid, Decimal("0"))
                if recorded - amount < 0:
                    product = products.get(pid)
                    unit = product.unit if product else None
                    warnings.append({
                        "product_id": pid,
                        "product_name": product.name if product else str(pid),
                        "unit": getattr(unit, "value", unit),
                        "recorded_stock": recorded,   # 기록상 재고
                        "required": amount,           # 이번 판매로 필요한 양
                        "shortage": amount - recorded,  # 모자란 양
                    })
        shortage_by_id = {w["product_id"]: w for w in warnings}

        # ---------- 4. 판매 저장 + 재고 차감 + 이력 기록 (한 번에 commit) ----------
        created = updated = 0
        notes = f"판매 업로드 ({_date_range_text([d for _, d in aggregated])})" if aggregated else None
        upload = SalesUpload(
            store_id=store_id,
            file_name=file_name,
            saved=True,
            total=total_rows,
            success=total_rows,
            failed=0,
        )
        try:
            db.add(upload)
            for key, data in aggregated.items():
                existing = existing_by_key.get(key)
                if existing:
                    existing.quantity = data["quantity"]
                    existing.revenue = data["revenue"]
                    updated += 1
                else:
                    menu_id, sale_date = key
                    db.add(Sale(
                        store_id=store_id,
                        menu_id=menu_id,
                        sale_date=sale_date,
                        quantity=data["quantity"],
                        revenue=data["revenue"],
                    ))
                    created += 1

            for product_id, amount in usage.items():
                short = shortage_by_id.get(product_id)
                if short:
                    # 기록상 재고만큼만 빼서 0으로 맞춘다 (#185). 이력 메모에 재고 부족 표시
                    InventoryService.apply_change(
                        db, store_id, product_id, -short["recorded_stock"], SALE_CHANGE_TYPE,
                        f"판매 차감(재고 부족): {notes} · 기록상 재고 {format_quantity(short['recorded_stock'])}, "
                        f"필요 {format_quantity(short['required'])}, 부족 {format_quantity(short['shortage'])} → 0으로 맞춤",
                        commit=False,
                    )
                else:
                    InventoryService.apply_change(
                        db, store_id, product_id, -amount, SALE_CHANGE_TYPE, notes, commit=False
                    )

            db.commit()
        except Exception:
            db.rollback()
            raise

        db.refresh(upload)
        message = "판매 데이터 업로드가 완료되었습니다."
        if warnings:
            message += (
                f" 재고 기록이 판매량보다 적은 재료 {len(warnings)}개는 재고를 0으로 맞췄습니다."
                " 재고 화면에서 실사로 맞춰주세요."
            )
        return _upload_result(upload, message, created, updated, [], warnings=warnings)

    @staticmethod
    def get_uploads(db: Session, store_id: int, limit: int = 20) -> list[SalesUpload]:
        """내 매장 업로드 이력 (최신순)."""
        return (
            db.query(SalesUpload)
            .filter(SalesUpload.store_id == store_id)
            .order_by(SalesUpload.id.desc())
            .limit(limit)
            .all()
        )

    @staticmethod
    def get_sales(
        db: Session,
        store_id: int,
        from_date: date | None = None,
        to_date: date | None = None,
        menu_id: int | None = None,
    ) -> list[Sale]:
        query = db.query(Sale).filter(Sale.store_id == store_id)

        if from_date:
            query = query.filter(Sale.sale_date >= from_date)
        if to_date:
            query = query.filter(Sale.sale_date <= to_date)
        if menu_id:
            query = query.filter(Sale.menu_id == menu_id)

        return query.order_by(Sale.sale_date.desc(), Sale.id).all()

    @staticmethod
    def get_daily_totals(db: Session, store_id: int, from_date: date, to_date: date) -> list[dict]:
        """[내부용] AI 배치 학습용 일별·메뉴별 판매 수량 합계 (#149).

        - 메뉴 기준 판매만 (menu_id 가 없는 옛 품목 기준 판매는 제외)
        - 판매 중지(is_active=false)된 메뉴의 과거 판매도 포함한다 (학습 데이터라서)
        - 판매가 없는 날은 행이 없다 (0 채우기는 AI 쪽에서)
        - 정렬: 날짜 → 메뉴 이름 → 메뉴 id
        """
        if db.get(Store, store_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="매장을 찾을 수 없습니다.")
        rows = (
            db.query(Sale.menu_id, Menu.name, Sale.sale_date, func.sum(Sale.quantity))
            .join(Menu, Sale.menu_id == Menu.id)
            .filter(Sale.store_id == store_id, Sale.sale_date >= from_date, Sale.sale_date <= to_date)
            .group_by(Sale.menu_id, Menu.name, Sale.sale_date)
            .order_by(Sale.sale_date, Menu.name, Sale.menu_id)
            .all()
        )
        return [
            {"store_id": store_id, "menu_id": menu_id, "menu_name": name, "sale_date": sale_date,
             "quantity": _round_quantity(Decimal(total))}
            for menu_id, name, sale_date, total in rows
        ]

    @staticmethod
    def delete_sale(db: Session, store_id: int, sale_id: int) -> None:
        """판매 기록 삭제. 메뉴 판매였으면 차감했던 재료를 레시피대로 되돌린다."""
        sale = db.query(Sale).filter(Sale.id == sale_id, Sale.store_id == store_id).first()
        if not sale:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="해당 판매 기록이 없습니다.")

        try:
            if sale.menu_id is not None:
                recipe = db.query(MenuRecipe).filter(MenuRecipe.menu_id == sale.menu_id).all()
                for item in recipe:
                    amount = _round_quantity(Decimal(sale.quantity) * Decimal(item.quantity))
                    if amount == 0:
                        continue
                    InventoryService.apply_change(
                        db,
                        store_id,
                        item.product_id,
                        amount,
                        SALE_CHANGE_TYPE,
                        f"판매 기록 삭제로 되돌림 ({sale.sale_date.isoformat()})",
                        commit=False,
                    )
            db.delete(sale)
            db.commit()
        except Exception:
            db.rollback()
            raise