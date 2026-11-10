from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft
from app.services.inventory_service import InventoryService


class OrderService:
    @staticmethod
    def create_order_from_draft(db: Session, store_id: int, draft: OrderDraft) -> Order:
        """승인된 초안으로 실제 발주를 만든다. commit 은 호출한 쪽(초안 승인)에서 한다.

        - 사장님 수정 수량이 있으면 그 값, 없으면 AI 추천 수량
        - 0개로 수정한 품목은 발주에서 뺀다
        """
        if db.query(Order.id).filter(Order.draft_id == draft.id).first():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="이미 발주가 생성된 초안입니다.")

        lines = []
        for item in draft.items:
            qty = item.adjusted_quantity if item.adjusted_quantity is not None else item.suggested_quantity
            if qty > 0:
                lines.append((item.product_id, qty))

        if not lines:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="발주할 품목이 없습니다. (모든 수량이 0) 반려(reject)를 이용하세요.",
            )

        order = Order(store_id=store_id, draft_id=draft.id, status="ORDERED")
        db.add(order)
        db.flush()  # order.id 발급
        for product_id, qty in lines:
            db.add(OrderItem(order_id=order.id, product_id=product_id, quantity=qty))
        db.flush()
        return order

    @staticmethod
    def get_orders(db: Session, store_id: int, order_status: str | None = None) -> list[Order]:
        query = db.query(Order).filter(Order.store_id == store_id)
        if order_status:
            query = query.filter(Order.status == order_status)
        return query.order_by(Order.created_at.desc(), Order.id.desc()).all()

    @staticmethod
    def get_order(db: Session, store_id: int, order_id: int) -> Order:
        # 다른 매장의 발주는 "없는 것"으로 취급 → 404
        order = db.query(Order).filter(Order.id == order_id, Order.store_id == store_id).first()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="발주 내역을 찾을 수 없습니다.")
        return order

    @staticmethod
    def receive_order(db: Session, store_id: int, order_id: int) -> Order:
        # 1. 발주서 확인
        order = OrderService.get_order(db, store_id, order_id)
        if order.status == "DELIVERED":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="이미 입고 처리된 발주입니다.")

        # 2. 입고 자동화 — 마지막에 한 번만 commit (하나라도 실패하면 전체 취소)
        for item in order.items:
            if item.quantity <= 0:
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