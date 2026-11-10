from sqlalchemy.orm import declarative_base

Base = declarative_base()

# 기존에 있던 모델들
from app.models.product import Product
from app.models.store import Store
from app.models.supplier import Supplier

# 👇 새로 추가된 재고 관련 모델
from app.models.inventory import Inventory, InventoryLog
from app.models.sale import Sale  # 맨 아랫줄에 추가
from app.models.order_draft import OrderDraft, OrderDraftItem # 아랫줄에 추가
from app.models.order import Order, OrderItem
from app.models.alert import Alert  # 맨 아랫줄 추가