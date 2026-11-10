from pydantic import BaseModel
from datetime import date

class SaleResponse(BaseModel):
    id: int
    store_id: int
    product_id: int
    sale_date: date
    quantity: int
    revenue: int

    class Config:
        from_attributes = True