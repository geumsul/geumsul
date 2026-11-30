import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.sale import Sale

REQUIRED_COLUMNS = {"product_id", "sale_date", "quantity", "revenue"}
MAX_ERRORS_IN_RESPONSE = 100

# 수량 컬럼 numeric(12,3) 범위: 소수 셋째 자리까지, 정수부 9자리
QUANTITY_STEP = Decimal("0.001")
QUANTITY_LIMIT = Decimal("1000000000")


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
    def process_csv_upload(db: Session, store_id: int, file_content: str) -> dict:
        reader = csv.DictReader(io.StringIO(file_content))

        # 1. 헤더 검사
        if not reader.fieldnames:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="빈 CSV 파일입니다.")
        headers = {h.strip() for h in reader.fieldnames if h}
        missing = REQUIRED_COLUMNS - headers
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"필수 컬럼이 없습니다: {', '.join(sorted(missing))}",
            )

        # 내 매장 품목 id 를 한 번에 가져와서 줄마다 DB 를 조회하지 않게 한다
        my_product_ids = {
            pid for (pid,) in db.query(Product.id).filter(Product.store_id == store_id).all()
        }

        # 2. 줄 단위 검증 + 같은 (품목, 날짜) 합산
        aggregated: dict[tuple[int, date], dict[str, Decimal | int]] = {}
        errors: list[dict] = []
        total_rows = 0

        for raw in reader:
            # 실제 파일의 줄 번호 (csv 모듈이 빈 줄을 건너뛰어도 정확함, 1행은 헤더)
            line_no = reader.line_num
            row = {}
            for key, value in raw.items():
                if key is None:  # 헤더보다 칸이 많은 줄의 남는 값은 무시
                    continue
                row[key.strip()] = (value or "").strip()

            if not any(row.values()):  # 완전히 빈 줄은 건너뜀 (실패로 세지 않음)
                continue
            total_rows += 1

            try:
                product_id = int(row["product_id"])
                sale_date = datetime.strptime(row["sale_date"], "%Y-%m-%d").date()
                quantity = Decimal(row["quantity"])
                revenue = int(row["revenue"])
            # Decimal("abc") 는 ValueError 가 아니라 InvalidOperation 을 낸다
            except (ValueError, InvalidOperation):
                errors.append({
                    "row": line_no,
                    "reason": "형식 오류 (product_id·revenue는 정수, quantity는 숫자, sale_date는 YYYY-MM-DD)",
                })
                continue

            # NaN·Infinity, 범위 초과, 소수 넷째 자리 이상은 DB 에 그대로 넣을 수 없으므로 실패 처리
            if (
                not quantity.is_finite()
                or abs(quantity) >= QUANTITY_LIMIT
                or quantity != quantity.quantize(QUANTITY_STEP)
            ):
                errors.append({"row": line_no, "reason": "수량은 소수 셋째 자리까지, 10억 미만으로 입력해주세요."})
                continue

            if quantity < 0 or revenue < 0:
                errors.append({"row": line_no, "reason": "수량과 매출은 0 이상이어야 합니다."})
                continue

            if product_id not in my_product_ids:
                errors.append({"row": line_no, "reason": f"내 매장에 없는 품목입니다. (product_id={product_id})"})
                continue

            key = (product_id, sale_date)
            if key not in aggregated:
                aggregated[key] = {"quantity": Decimal("0"), "revenue": 0}
            aggregated[key]["quantity"] += quantity
            aggregated[key]["revenue"] += revenue

        # 3. 저장: 같은 (품목, 날짜) 기록이 이미 있으면 덮어쓴다
        #    → 같은 파일을 두 번 올려도 수량이 두 배가 되지 않는다
        created = updated = 0
        for (product_id, sale_date), data in aggregated.items():
            existing = (
                db.query(Sale)
                .filter(
                    Sale.store_id == store_id,
                    Sale.product_id == product_id,
                    Sale.sale_date == sale_date,
                )
                .first()
            )
            if existing:
                existing.quantity = data["quantity"]
                existing.revenue = data["revenue"]
                updated += 1
            else:
                db.add(Sale(
                    store_id=store_id,
                    product_id=product_id,
                    sale_date=sale_date,
                    quantity=data["quantity"],
                    revenue=data["revenue"],
                ))
                created += 1

        db.commit()

        return {
            "message": "판매 데이터 업로드가 완료되었습니다.",
            "total_rows": total_rows,
            "created": created,
            "updated": updated,
            "failed": len(errors),
            "errors": errors[:MAX_ERRORS_IN_RESPONSE],
        }

    @staticmethod
    def get_sales(
        db: Session,
        store_id: int,
        from_date: date | None = None,
        to_date: date | None = None,
        product_id: int | None = None,
    ) -> list[Sale]:
        query = db.query(Sale).filter(Sale.store_id == store_id)

        if from_date:
            query = query.filter(Sale.sale_date >= from_date)
        if to_date:
            query = query.filter(Sale.sale_date <= to_date)
        if product_id:
            query = query.filter(Sale.product_id == product_id)

        return query.order_by(Sale.sale_date.desc(), Sale.product_id).all()

    @staticmethod
    def delete_sale(db: Session, store_id: int, sale_id: int) -> None:
        sale = db.query(Sale).filter(Sale.id == sale_id, Sale.store_id == store_id).first()
        if not sale:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="해당 판매 기록이 없습니다.")
        db.delete(sale)
        db.commit()