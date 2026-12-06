from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.enums import DraftItemLogChangeType
from app.models.order import Order
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.order_draft_item_log import OrderDraftItemLog
from app.models.product import Product
from app.schemas.order_draft import OrderDraftItemUpdate
from app.services.order_service import OrderService


class OrderDraftService:
    @staticmethod
    def get_drafts(db: Session, store_id: int, draft_status: str | None = None) -> list[OrderDraft]:
        query = db.query(OrderDraft).filter(OrderDraft.store_id == store_id)
        if draft_status:
            query = query.filter(OrderDraft.status == draft_status)
        return query.order_by(OrderDraft.created_at.desc(), OrderDraft.id.desc()).all()

    @staticmethod
    def get_draft(db: Session, store_id: int, draft_id: int) -> OrderDraft:
        # 다른 매장의 초안은 "없는 것"으로 취급 → 404
        draft = (
            db.query(OrderDraft)
            .filter(OrderDraft.id == draft_id, OrderDraft.store_id == store_id)
            .first()
        )
        if not draft:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="발주 초안을 찾을 수 없습니다.")
        return draft

    @staticmethod
    def _ensure_pending(draft: OrderDraft) -> None:
        if draft.status == "EXPIRED":
            # 재승인(409)과 맞춰서, 이미 끝난 초안이라 지금 상태와 충돌 → 409 (#79 리뷰)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="날짜가 지나 만료된 초안입니다. 새 초안을 만들어 주세요.",
            )
        if draft.status != "PENDING":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"이미 {draft.status} 처리된 초안입니다.",
            )

    @staticmethod
    def adjust_item_quantity(
        db: Session,
        store_id: int,
        draft_id: int,
        item_id: int,
        data: OrderDraftItemUpdate,
        user_id: int | None = None,
    ) -> OrderDraftItem:
        # 1. 내 매장 초안인지, 아직 대기 중인지 확인
        draft = OrderDraftService.get_draft(db, store_id, draft_id)
        OrderDraftService._ensure_pending(draft)

        # 2. 그 초안에 속한 품목인지 확인 (다른 초안의 item_id 로 수정하는 것 방지)
        item = (
            db.query(OrderDraftItem)
            .filter(OrderDraftItem.id == item_id, OrderDraftItem.draft_id == draft.id)
            .first()
        )
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="해당 초안에 그 품목이 없습니다.")

        # 3. 수정 전 수량 (한 번도 안 고쳤으면 AI 추천 수량)
        before = item.adjusted_quantity if item.adjusted_quantity is not None else item.suggested_quantity
        after = data.adjusted_quantity

        # 값이 그대로면 이력을 남기지 않는다 (학습 데이터에 의미 없는 줄이 쌓이지 않도록)
        if before == after and item.adjusted_quantity is not None:
            return item

        item.adjusted_quantity = after
        # 지금 추천 수량을 기준으로 기억해 두고, 재생성 때 추천이 바뀌면 이 수정값을 초기화한다 (#78)
        item.adjusted_base_quantity = item.suggested_quantity
        item.previous_adjusted_quantity = None  # 사장님이 다시 봤으니 "초기화됨" 표시는 지운다

        # 4. 수정 이력 저장 (피드백 학습용)
        db.add(OrderDraftItemLog(
            store_id=store_id,
            draft_id=draft.id,
            item_id=item.id,
            product_id=item.product_id,
            suggested_quantity=item.suggested_quantity,
            before_quantity=before,
            after_quantity=after,
            changed_by=user_id,
            change_type=DraftItemLogChangeType.OWNER_EDIT,
        ))
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def get_item_logs(db: Session, store_id: int, draft_id: int) -> list[OrderDraftItemLog]:
        draft = OrderDraftService.get_draft(db, store_id, draft_id)
        return (
            db.query(OrderDraftItemLog)
            .filter(OrderDraftItemLog.draft_id == draft.id, OrderDraftItemLog.store_id == store_id)
            .order_by(OrderDraftItemLog.id)
            .all()
        )

    @staticmethod
    def approve_draft(db: Session, store_id: int, draft_id: int) -> tuple[OrderDraft, list[Order]]:
        """초안 승인 + 거래처별 발주 자동 생성 (전부 성공해야 저장, #65).

        - 이미 APPROVED 인 초안 → 409 (중복 승인 방지)
        - REJECTED 인 초안 → 400
        - 동시에 두 번 승인 요청이 와도 초안 행을 잠가서(FOR UPDATE) 한 번만 처리
        """
        draft = (
            db.query(OrderDraft)
            .filter(OrderDraft.id == draft_id, OrderDraft.store_id == store_id)
            .with_for_update()
            .first()
        )
        if not draft:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="발주 초안을 찾을 수 없습니다.")
        if draft.status == "APPROVED":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="이미 승인된 초안입니다.")
        OrderDraftService._ensure_pending(draft)

        try:
            orders = OrderService.create_orders_from_draft(db, store_id, draft)  # 실패하면 승인도 취소
            draft.status = "APPROVED"
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(draft)
        for order in orders:
            db.refresh(order)
        return draft, orders

    @staticmethod
    def reject_draft(db: Session, store_id: int, draft_id: int) -> OrderDraft:
        draft = OrderDraftService.get_draft(db, store_id, draft_id)
        OrderDraftService._ensure_pending(draft)

        draft.status = "REJECTED"
        db.commit()
        db.refresh(draft)
        return draft

    @staticmethod
    def expire_pending_drafts(db: Session, store_id: int, before=None) -> list[int]:
        """매장의 대기(PENDING) 초안을 만료(EXPIRED) 처리하고 id 목록을 돌려준다 (#79). commit 은 호출한 쪽에서.

        before(UTC datetime)를 주면 그 시각 이전에 만든 초안만 만료한다.
        """
        query = db.query(OrderDraft).filter(OrderDraft.store_id == store_id, OrderDraft.status == "PENDING")
        if before is not None:
            query = query.filter(OrderDraft.created_at < before)
        drafts = query.order_by(OrderDraft.id).with_for_update().all()
        for draft in drafts:
            draft.status = "EXPIRED"
        db.flush()  # 새 PENDING 초안을 넣기 전에 반영 (매장당 PENDING 1개 인덱스)
        return [draft.id for draft in drafts]

    @staticmethod
    def create_dummy_draft(db: Session, store_id: int) -> dict:
        """[테스트용] AI(승범 담당)가 초안을 만들었다고 가정하고 품목 1개짜리 초안을 만든다.

        매장당 대기 초안은 1개라서(#79) 기존 대기 초안은 만료(EXPIRED) 처리한다.
        """
        product = (
            db.query(Product)
            .filter(Product.store_id == store_id, Product.is_active.is_(True))
            .order_by(Product.id)
            .first()
        )
        if not product:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="매장에 등록된 품목이 없습니다.")

        OrderDraftService.expire_pending_drafts(db, store_id)
        draft = OrderDraft(store_id=store_id, status="PENDING")
        db.add(draft)
        db.flush()

        item = OrderDraftItem(
            draft_id=draft.id,
            product_id=product.id,
            suggested_quantity=10,
            explanation={
                "factors": [{"feature": "dummy", "label": "테스트용 더미 초안 (예측값 아님)", "effect": None}],
                "cold_start": False,
            },
        )
        db.add(item)
        db.commit()
        return {"message": "테스트용 발주 초안이 생성되었습니다!", "draft_id": draft.id, "item_id": item.id}