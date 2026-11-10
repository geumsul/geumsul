from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.db.session import get_db
from app.schemas.order_draft import OrderDraftResponse, OrderDraftItemUpdate, OrderDraftItemResponse
from app.services.order_draft_service import OrderDraftService

router = APIRouter()

@router.get("/", response_model=List[OrderDraftResponse])
def get_order_drafts(store_id: int, db: Session = Depends(get_db)):
    return OrderDraftService.get_drafts(db, store_id)

@router.get("/{draft_id}", response_model=OrderDraftResponse)
def get_order_draft(draft_id: int, store_id: int, db: Session = Depends(get_db)):
    return OrderDraftService.get_draft(db, draft_id, store_id)

@router.patch("/items/{item_id}", response_model=OrderDraftItemResponse)
def adjust_draft_item(item_id: int, item_update: OrderDraftItemUpdate, db: Session = Depends(get_db)):
    return OrderDraftService.adjust_item_quantity(db, item_id, item_update)

@router.post("/{draft_id}/approve", response_model=OrderDraftResponse)
def approve_draft(draft_id: int, store_id: int, db: Session = Depends(get_db)):
    return OrderDraftService.update_draft_status(db, draft_id, store_id, "APPROVED")

@router.post("/{draft_id}/reject", response_model=OrderDraftResponse)
def reject_draft(draft_id: int, store_id: int, db: Session = Depends(get_db)):
    return OrderDraftService.update_draft_status(db, draft_id, store_id, "REJECTED")
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.product import Product
from fastapi import HTTPException

@router.post("/dummy", description="[테스트용] 승범님의 AI가 초안을 생성해 줬다고 가정합니다.")
def create_dummy_draft(store_id: int, db: Session = Depends(get_db)):
    # 해당 매장의 아무 품목이나 하나 가져옵니다.
    product = db.query(Product).filter(Product.store_id == store_id).first()
    if not product:
        raise HTTPException(status_code=400, detail="매장에 등록된 품목이 없습니다.")
    
    # 1. 발주 초안 봉투(OrderDraft) 생성
    draft = OrderDraft(store_id=store_id, status="PENDING")
    db.add(draft)
    db.commit()
    db.refresh(draft)
    
    # 2. 봉투 안에 추천 품목(OrderDraftItem) 담기
    item = OrderDraftItem(
        draft_id=draft.id,
        product_id=product.id,
        suggested_quantity=10,
        predict_reason="내일 기온 하락으로 국물류 재료 수요 증가 예상"
    )
    db.add(item)
    db.commit()
    
    return {"message": "테스트용 발주 초안이 생성되었습니다!", "draft_id": draft.id, "item_id": item.id}    