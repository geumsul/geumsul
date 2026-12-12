"""모든 ORM 모델을 한 곳에서 import 해서 Base.metadata 에 등록한다.

- app.models.xxx 를 어디서든 import 하면 이 파일이 먼저 실행되므로
  relationship("User") 같은 문자열 참조가 항상 해석된다.
- alembic/env.py 와 테스트(create_all)도 이 파일 덕분에 모든 테이블을 인식한다.
- 새 모델을 만들면 반드시 여기에 한 줄 추가할 것!
"""
from app.models.user import User, UserRole
from app.models.store import Store
from app.models.supplier import Supplier
from app.models.product import Product
from app.models.menu import Menu, MenuRecipe
from app.models.menu_alias import MenuAlias
from app.models.inventory import Inventory, InventoryLog
from app.models.sale import Sale
from app.models.sales_upload import SalesUpload
from app.models.order_draft import OrderDraft, OrderDraftItem
from app.models.order_draft_item_log import OrderDraftItemLog
from app.models.order import Order, OrderItem
from app.models.alert import Alert
from app.models.forecast import ModelVersion, Forecast
from app.models.store_event import StoreEvent

__all__ = [
    "User",
    "UserRole",
    "Store",
    "Supplier",
    "Product",
    "Menu",
    "MenuRecipe",
    "MenuAlias",
    "Inventory",
    "InventoryLog",
    "Sale",
    "SalesUpload",
    "OrderDraft",
    "OrderDraftItem",
    "OrderDraftItemLog",
    "Order",
    "OrderItem",
    "Alert",
    "ModelVersion",
    "Forecast",
    "StoreEvent",
]