from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft
from app.services.inventory_service import InventoryService


class OrderService:
    @staticmethod
    def create_order_from_draft(db: Session, draft_id: int, store_id: int):
        # 1. 승인된 초안 가져오기
        draft = db.query(OrderDraft).filter(OrderDraft.id == draft_id, OrderDraft.store_id == store_id).first()
        if not draft:
            raise HTTPException(status_code=404, detail="초안을 찾을 수 없습니다.")
        if draft.status != "APPROVED":
            raise HTTPException(status_code=400, detail="승인(APPROVED)된 초안만 발주할 수 있습니다.")

        # 2. 실제 발주(Order) 생성
        new_order = Order(store_id=store_id, status="ORDERED")
        db.add(new_order)
        db.flush()  # id를 먼저 발급받음

        # 3. 초안의 아이템 복사 (사장님 수정 수량이 있으면 그걸 쓰고, 없으면 AI 수량을 씀)
        for item in draft.items:
            final_quantity = item.adjusted_quantity if item.adjusted_quantity is not None else item.suggested_quantity

            order_item = OrderItem(
                order_id=new_order.id,
                product_id=item.product_id,
                quantity=final_quantity
            )
            db.add(order_item)

        db.commit()
        db.refresh(new_order)
        return new_order

    @staticmethod
    def get_orders(db: Session, store_id: int):
        return db.query(Order).filter(Order.store_id == store_id).order_by(Order.created_at.desc()).all()

    @staticmethod
    def receive_order(db: Session, order_id: int, store_id: int):
        # 1. 발주서 확인
        order = db.query(Order).filter(Order.id == order_id, Order.store_id == store_id).first()
        if not order:
            raise HTTPException(status_code=404, detail="발주 내역을 찾을 수 없습니다.")
        if order.status == "DELIVERED":
            raise HTTPException(status_code=400, detail="이미 입고 처리된 발주입니다.")

        # 2. 입고 자동화 — 품목마다 commit 하지 않고 마지막에 한 번만 commit
        #    (중간에 하나라도 실패하면 전체가 취소되어 "일부만 입고"되는 일이 없음)
        for item in order.items:
            if item.quantity <= 0:  # 사장님이 0개로 수정한 품목은 입고할 게 없음
                continue
            InventoryService.apply_change(
                db,
                store_id=store_id,
                product_id=item.product_id,
                amount=item.quantity,
                change_type="RECEIVE",
                notes=f"발주번호 #{order.id} 자동 입고",
                commit=False,
            )

        # 3. 발주 상태를 '입고완료(DELIVERED)'로 변경
        order.status = "DELIVERED"
        db.commit()
        db.refresh(order)
        return order