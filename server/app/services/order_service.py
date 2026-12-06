from collections import defaultdict
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.order_draft import OrderDraft
from app.models.product import Product
from app.models.supplier import Supplier
from app.services.dashboard_service import _orders_amount, kst_start_utc, today_kst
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
        - 발주 품목에 그 시점의 품목 리드타임을 저장한다 (#121). 입고 예정일은 저장값으로 계산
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
        rows = (
            db.query(Product.id, Product.supplier_id, Product.name, Product.lead_time)
            .filter(Product.store_id == store_id, Product.id.in_([pid for pid, _ in lines]))
            .all()
        )
        product_info = {pid: (sid, name) for pid, sid, name, _ in rows}
        lead_times = {pid: lead_time for pid, _, _, lead_time in rows}  # 발주 시점 리드타임 (#121)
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
                db.add(OrderItem(
                    order_id=order.id,
                    product_id=product_id,
                    quantity=qty,
                    lead_time=lead_times.get(product_id),  # 발주 시점 리드타임 저장 (#121)
                ))
            orders.append(order)
        db.flush()
        return orders

    @staticmethod
    def get_orders(
        db: Session,
        store_id: int,
        order_status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[Order]:
        """발주 목록. date_from ~ date_to 는 한국 시간 발주일 기준, 양 끝 포함 (#120)."""
        if date_from and date_to and date_from > date_to:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="조회 시작일(from)이 종료일(to)보다 늦습니다."
            )
        query = db.query(Order).filter(Order.store_id == store_id)
        if order_status:
            query = query.filter(Order.status == order_status)
        if date_from:
            query = query.filter(Order.created_at >= kst_start_utc(date_from))
        if date_to:
            # to 날짜 하루 전체 포함 → 다음 날 00:00(KST) 미만
            query = query.filter(Order.created_at < kst_start_utc(date_to + timedelta(days=1)))
        return query.order_by(Order.created_at.desc(), Order.id.desc()).all()

    @staticmethod
    def get_monthly_summary(db: Session, store_id: int, month: str | None = None) -> dict:
        """한 달(한국 시간) 발주 집계 (#120). month 는 YYYY-MM, 없으면 이번 달.

        - order_count: 그 달에 만든 발주 건수
        - total_amount: 그 달 발주 금액 합 (대시보드 이번 주 발주액과 같은 규칙:
          발주 없으면 0, 발주는 있는데 단가 있는 품목이 하나도 없으면 null)
        - pending_count: 그 달 발주 중 아직 입고 안 된(ORDERED) 건수
        """
        if month:
            year, mon = (int(v) for v in month.split("-"))
            first_day = date(year, mon, 1)
        else:
            first_day = today_kst().replace(day=1)
        next_first = (first_day + timedelta(days=32)).replace(day=1)
        start_utc, end_utc = kst_start_utc(first_day), kst_start_utc(next_first)

        in_month = db.query(Order).filter(
            Order.store_id == store_id, Order.created_at >= start_utc, Order.created_at < end_utc
        )
        return {
            "month": first_day.strftime("%Y-%m"),
            "start_date": first_day,
            "end_date": next_first - timedelta(days=1),
            "order_count": in_month.count(),
            "total_amount": _orders_amount(db, store_id, start_utc, end_utc),
            "pending_count": in_month.filter(Order.status == "ORDERED").count(),
        }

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