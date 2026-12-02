from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft
from app.models.product import Product
from app.models.supplier import Supplier
from app.services.inventory_service import InventoryService


class OrderService:
    @staticmethod
    def create_orders_from_draft(db: Session, store_id: int, draft: OrderDraft) -> list[Order]:
        """승인된 초안으로 실제 발주를 만든다. 품목의 거래처별로 발주를 나눈다 (#65).

        commit 은 호출한 쪽(초안 승인)에서 한다.
        - 사장님 수정 수량이 있으면 그 값, 없으면 추천 수량
        - 0개로 수정한 품목은 발주에서 뺀다
        - 발주할 품목 중 거래처가 지정되지 않은 게 있으면 400 (품목명 목록, PR #76 리뷰 PM 결정)
          → 승인·발주가 하나도 생기지 않고 초안은 PENDING 그대로
        - 발주 순서: 거래처 id 오름차순
        - 발주에 그 시점의 거래처 id·이름을 저장한다 (#80). 조회는 저장값을 쓴다
        """
        if db.query(Order.id).filter(Order.draft_id == draft.id).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="이미 발주가 생성된 초안입니다.")

        lines = []
        for item in sorted(draft.items, key=lambda i: i.id):
            qty = item.adjusted_quantity if item.adjusted_quantity is not None else item.suggested_quantity
            if qty > 0:
                lines.append((item.product_id, qty))

        if not lines:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="발주할 품목이 없습니다. (모든 수량이 0) 반려(reject)를 이용하세요.",
            )

        # 품목 → (거래처, 이름). 삭제된 품목이어도 거래처 정보는 그대로 쓴다
        product_info = {
            pid: (sid, name)
            for pid, sid, name in db.query(Product.id, Product.supplier_id, Product.name)
            .filter(Product.store_id == store_id, Product.id.in_([pid for pid, _ in lines]))
            .all()
        }
        unassigned = [
            product_info.get(pid, (None, f"품목 #{pid}"))[1]
            for pid, _ in lines
            if product_info.get(pid, (None, None))[0] is None
        ]
        if unassigned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"거래처가 지정되지 않은 품목이 있어 발주할 수 없습니다: {', '.join(unassigned)}",
            )

        groups: dict[int, list] = defaultdict(list)
        for product_id, qty in lines:
            groups[product_info[product_id][0]].append((product_id, qty))

        supplier_names = {
            sid: name
            for sid, name in db.query(Supplier.id, Supplier.name)
            .filter(Supplier.store_id == store_id, Supplier.id.in_(list(groups)))
            .all()
        }

        orders = []
        for supplier_id in sorted(groups):
            order = Order(
                store_id=store_id,
                draft_id=draft.id,
                status="ORDERED",
                supplier_id=supplier_id,
                supplier_name=supplier_names.get(supplier_id),
            )
            db.add(order)
            db.flush()  # order.id 발급
            for product_id, qty in groups[supplier_id]:
                db.add(OrderItem(order_id=order.id, product_id=product_id, quantity=qty))
            orders.append(order)
        db.flush()
        return orders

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