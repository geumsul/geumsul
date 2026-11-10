from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.inventory import Inventory, InventoryLog
from app.models.product import Product
from app.schemas.inventory import InventoryReceive, InventoryAdjust

class InventoryService:
    @staticmethod
    def get_inventory_status(db: Session, store_id: int):
        # 현재 매장의 모든 재고를 가져오되, 품목 테이블과 비교하여 부족 상태(is_low_stock) 계산
        inventories = db.query(Inventory).filter(Inventory.store_id == store_id).all()
        result = []
        for inv in inventories:
            product = db.query(Product).filter(Product.id == inv.product_id).first()
            if product:
                is_low = inv.quantity <= product.safety_stock
                result.append({
                    "id": inv.id,
                    "store_id": inv.store_id,
                    "product_id": inv.product_id,
                    "product_name": product.name,
                    "quantity": inv.quantity,
                    "safety_stock": product.safety_stock,
                    "is_low_stock": is_low,
                    "last_updated": inv.last_updated
                })
        return result

    @staticmethod
    def _update_inventory(db: Session, store_id: int, product_id: int, amount: int, change_type: str, notes: str):
        # 1. 품목 존재 확인
        product = db.query(Product).filter(Product.id == product_id, Product.store_id == store_id).first()
        if not product:
            raise HTTPException(status_code=404, detail="해당 매장에 품목이 존재하지 않습니다.")

        # 2. 기존 재고 확인 (한 번도 입고 안 됐으면 0으로 새로 생성)
        inventory = db.query(Inventory).filter(Inventory.store_id == store_id, Inventory.product_id == product_id).first()
        if not inventory:
            inventory = Inventory(store_id=store_id, product_id=product_id, quantity=0)
            db.add(inventory)
            db.flush() # id 먼저 생성

        # 3. 수량 계산
        new_quantity = inventory.quantity + amount
        if new_quantity < 0:
            raise HTTPException(status_code=400, detail="재고는 0보다 작을 수 없습니다.")
        inventory.quantity = new_quantity
        
        # 4. 변동 이력(Log) 저장
        log = InventoryLog(
            store_id=store_id,
            product_id=product_id,
            change_type=change_type,
            amount=amount,
            after_quantity=new_quantity,
            notes=notes
        )
        db.add(log)
        db.commit()
        db.refresh(inventory)
        return inventory

    @staticmethod
    def receive_inventory(db: Session, data: InventoryReceive):
        return InventoryService._update_inventory(db, data.store_id, data.product_id, data.amount, "RECEIVE", data.notes)

    @staticmethod
    def adjust_inventory(db: Session, data: InventoryAdjust):
        return InventoryService._update_inventory(db, data.store_id, data.product_id, data.amount, data.change_type, data.notes)