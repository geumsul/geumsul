from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.schemas.order_draft import OrderDraftItemUpdate

class OrderDraftService:
    @staticmethod
    def get_drafts(db: Session, store_id: int):
        return db.query(OrderDraft).filter(OrderDraft.store_id == store_id).order_by(OrderDraft.created_at.desc()).all()

    @staticmethod
    def get_draft(db: Session, draft_id: int, store_id: int):
        draft = db.query(OrderDraft).filter(OrderDraft.id == draft_id, OrderDraft.store_id == store_id).first()
        if not draft:
            raise HTTPException(status_code=404, detail="발주 초안을 찾을 수 없습니다.")
        return draft

    @staticmethod
    def adjust_item_quantity(db: Session, item_id: int, item_update: OrderDraftItemUpdate):
        item = db.query(OrderDraftItem).filter(OrderDraftItem.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="해당 품목을 찾을 수 없습니다.")
        
        item.adjusted_quantity = item_update.adjusted_quantity
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update_draft_status(db: Session, draft_id: int, store_id: int, status: str):
        draft = OrderDraftService.get_draft(db, draft_id, store_id)
        if draft.status != "PENDING":
            raise HTTPException(status_code=400, detail=f"이미 {draft.status} 처리된 초안입니다.")
            
        draft.status = status
        db.commit()
        db.refresh(draft)
        # TODO: APPROVED인 경우, 여기서 실제 발주(Order) 테이블로 데이터를 넘기는 로직이 추가될 예정입니다.
        return draft