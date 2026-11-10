from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.db.session import get_db
from app.schemas.sale import SaleResponse
from app.services.sale_service import SaleService

router = APIRouter()

@router.post("/upload")
async def upload_sales_csv(
    store_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="CSV 파일만 업로드 가능합니다.")
    
    # 비동기로 파일 읽어오기
    content = await file.read()
    # 한글 깨짐 방지를 위해 utf-8 또는 euc-kr(한국 POS기 특성) 디코딩 지원
    try:
        decoded_content = content.decode("utf-8")
    except UnicodeDecodeError:
        decoded_content = content.decode("euc-kr")
        
    result = SaleService.process_csv_upload(db, store_id, decoded_content)
    return result

@router.get("/", response_model=List[SaleResponse])
def get_sales(
    store_id: int,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    product_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    return SaleService.get_sales(db, store_id, from_date, to_date, product_id)
@router.delete("/{sale_id}")
def delete_sale(sale_id: int, db: Session = Depends(get_db)):
    SaleService.delete_sale(db, sale_id)
    return {"message": "판매 기록이 삭제되었습니다."}