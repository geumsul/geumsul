from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.models.inventory import Inventory, InventoryLog
from app.models.product import Product
from app.schemas.common import format_quantity
from app.schemas.inventory import InventoryAdjust, InventoryReceive, InventoryStocktake


class InventoryService:
    @staticmethod
    def get_inventory_status(db: Session, store_id: int, low_only: bool = False) -> list[dict]:
        """내 매장 '모든 품목'의 재고. 재고 기록이 없는 품목은 수량 0 으로 보여준다."""
        rows = (
            db.query(Product, Inventory)
            .outerjoin(
                Inventory,
                and_(Inventory.product_id == Product.id, Inventory.store_id == store_id),
            )
            .filter(Product.store_id == store_id, Product.is_active.is_(True))  # 삭제된 품목은 숨김 (#41)
            .order_by(Product.id)
            .all()
        )

        result = []
        for product, inventory in rows:
            quantity = inventory.quantity if inventory else 0
            safety_stock = product.safety_stock or 0
            is_low = quantity <= safety_stock
            if low_only and not is_low:
                continue
            result.append({
                "product_id": product.id,
                "product_name": product.name,
                "unit": product.unit,
                "quantity": quantity,
                "safety_stock": safety_stock,
                "is_low_stock": is_low,
                "last_updated": inventory.last_updated if inventory else None,
            })
        return result

    @staticmethod
    def get_logs(db: Session, store_id: int, product_id: int | None = None, limit: int = 50) -> list[InventoryLog]:
        query = db.query(InventoryLog).filter(InventoryLog.store_id == store_id)
        if product_id:
            query = query.filter(InventoryLog.product_id == product_id)
        return query.order_by(InventoryLog.id.desc()).limit(limit).all()

    @staticmethod
    def apply_change(
        db: Session,
        store_id: int,
        product_id: int,
        amount: Decimal,
        change_type: str,
        notes: str | None,
        commit: bool = True,
    ) -> Inventory:
        """재고 수량 변경 + 이력 기록. 입고·실사·폐기·발주 입고·판매 차감이 모두 이 함수를 거친다.

        commit=False 로 부르면 여러 품목을 한 번에 처리한 뒤 호출한 쪽에서 commit 한다.
        (발주 입고처럼 '전부 성공 아니면 전부 취소'가 필요한 경우)
        """
        # 1. 내 매장 품목인지 확인
        product = (
            db.query(Product)
            .filter(Product.id == product_id, Product.store_id == store_id)
            .first()
        )
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="해당 매장에 품목이 존재하지 않습니다.")

        # 2. 재고 행 가져오기 (없으면 0 으로 새로 생성)
        inventory = (
            db.query(Inventory)
            .filter(Inventory.store_id == store_id, Inventory.product_id == product_id)
            .first()
        )
        if not inventory:
            inventory = Inventory(store_id=store_id, product_id=product_id, quantity=0)
            db.add(inventory)
            db.flush()

        # 3. 수량 계산 (음수 재고 금지)
        new_quantity = inventory.quantity + amount
        if new_quantity < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "재고는 0보다 작을 수 없습니다. "
                    f"(현재 {format_quantity(inventory.quantity)}, 변동 {format_quantity(amount)})"
                ),
            )
        inventory.quantity = new_quantity

        # 4. 변동 이력 저장
        db.add(InventoryLog(
            store_id=store_id,
            product_id=product_id,
            change_type=change_type,
            amount=amount,
            after_quantity=new_quantity,
            notes=notes,
        ))

        if commit:
            db.commit()
            db.refresh(inventory)
        else:
            db.flush()
        return inventory

    @staticmethod
    def receive_inventory(db: Session, store_id: int, data: InventoryReceive) -> Inventory:
        return InventoryService.apply_change(
            db, store_id, data.product_id, data.amount, "RECEIVE", data.notes
        )

    @staticmethod
    def adjust_inventory(db: Session, store_id: int, data: InventoryAdjust) -> Inventory:
        return InventoryService.apply_change(
            db, store_id, data.product_id, data.amount, data.change_type, data.notes
        )

    @staticmethod
    def stocktake(db: Session, store_id: int, data: InventoryStocktake) -> dict:
        """재고 실사: 실제로 센 수량을 받아 (실제 - 장부) 차이만큼 반영하고 ADJUST 이력을 남긴다.

        차이가 0 이어도 "이 시각에 실사했다"는 기록으로 이력을 남긴다.
        """
        product = (
            db.query(Product)
            .filter(Product.id == data.product_id, Product.store_id == store_id)
            .first()
        )
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="해당 매장에 품목이 존재하지 않습니다.")

        inventory = (
            db.query(Inventory)
            .filter(Inventory.store_id == store_id, Inventory.product_id == data.product_id)
            .first()
        )
        before = Decimal(inventory.quantity) if inventory else Decimal("0")
        actual = Decimal(data.actual_quantity)
        difference = actual - before

        notes = f"실사: 장부 {format_quantity(before)} → 실제 {format_quantity(actual)}"
        if data.notes:
            notes += f" ({data.notes})"

        updated = InventoryService.apply_change(
            db, store_id, data.product_id, difference, "ADJUST", notes
        )
        return {
            "message": "실사 결과가 반영되었습니다.",
            "product_id": data.product_id,
            "before_quantity": before,
            "actual_quantity": actual,
            "difference": difference,
            "current_quantity": updated.quantity,
        }