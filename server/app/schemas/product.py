from pydantic import BaseModel
from typing import Optional

class ProductCreate(BaseModel):
    name: str             # 품목명
    category: str         # 카테고리
    price: int            # 단가
    current_stock: int    # 현재 재고량

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    price: Optional[int] = None
    current_stock: Optional[int] = None