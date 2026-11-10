import csv
import io
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.sale import Sale
from app.models.product import Product

class SaleService:
    @staticmethod
    def process_csv_upload(db: Session, store_id: int, file_content: str):
        reader = csv.DictReader(io.StringIO(file_content))
        
        # 1. 파이썬 메모리 딕셔너리에서 같은 품목, 같은 날짜의 데이터를 먼저 모두 더합니다.
        aggregated_data = {}
        for row in reader:
            try:
                product_id = int(row['product_id'])
                sale_date = datetime.strptime(row['sale_date'].strip(), "%Y-%m-%d").date()
                quantity = int(row['quantity'])
                revenue = int(row['revenue'])
            except (KeyError, ValueError):
                continue # 양식에 맞지 않는 줄은 무시
                
            key = (product_id, sale_date)
            if key not in aggregated_data:
                aggregated_data[key] = {"quantity": 0, "revenue": 0}
            
            aggregated_data[key]["quantity"] += quantity
            aggregated_data[key]["revenue"] += revenue

        # 2. 뭉쳐진 데이터를 바탕으로 DB를 업데이트합니다.
        for (product_id, sale_date), data in aggregated_data.items():
            # 해당 매장에 존재하는 품목인지 검증
            product = db.query(Product).filter(Product.id == product_id, Product.store_id == store_id).first()
            if not product:
                continue
                
            existing_sale = db.query(Sale).filter(
                Sale.store_id == store_id,
                Sale.product_id == product_id,
                Sale.sale_date == sale_date
            ).first()

            if existing_sale:
                existing_sale.quantity += data["quantity"]
                existing_sale.revenue += data["revenue"]
            else:
                new_sale = Sale(
                    store_id=store_id,
                    product_id=product_id,
                    sale_date=sale_date,
                    quantity=data["quantity"],
                    revenue=data["revenue"]
                )
                db.add(new_sale)
        
        db.commit()
        return {"message": "판매 데이터 CSV 업로드 및 처리가 완료되었습니다."}

    @staticmethod
    def get_sales(db: Session, store_id: int, from_date: str = None, to_date: str = None, product_id: int = None):
        query = db.query(Sale).filter(Sale.store_id == store_id)
        
        if from_date:
            query = query.filter(Sale.sale_date >= from_date)
        if to_date:
            query = query.filter(Sale.sale_date <= to_date)
        if product_id:
            query = query.filter(Sale.product_id == product_id)
            
        return query.order_by(Sale.sale_date.desc()).all()
    @staticmethod
    def delete_sale(db: Session, sale_id: int):
        db_sale = db.query(Sale).filter(Sale.id == sale_id).first()
        if not db_sale:
            raise HTTPException(status_code=404, detail="해당 판매 기록이 없습니다.")
        db.delete(db_sale)
        db.commit()