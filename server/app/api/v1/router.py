from fastapi import APIRouter

from app.api.v1.endpoints import auth, health, menus, products, stores, suppliers, users, inventory, sales, order_drafts, orders, dashboard, alerts, forecasts, model_versions, store_events, menu_aliases

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(stores.router, prefix="/stores", tags=["stores"])
api_router.include_router(suppliers.router, prefix="/suppliers", tags=["suppliers"])

# 👇 새로 추가된 재고(inventory) 라우터
api_router.include_router(inventory.router, prefix="/inventory", tags=["inventory"])
api_router.include_router(sales.router, prefix="/sales", tags=["sales"]) # 하단에 추가
api_router.include_router(order_drafts.router, prefix="/order-drafts", tags=["order-drafts"])
api_router.include_router(orders.router, prefix="/orders", tags=["orders"]) # 하단 라우터 등록
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"]) # 하단 등록
api_router.include_router(alerts.router, prefix="/alerts", tags=["alerts"])
api_router.include_router(menus.router, prefix="/menus", tags=["menus"])
api_router.include_router(forecasts.router, prefix="/forecasts", tags=["forecasts"])
api_router.include_router(model_versions.router, prefix="/model-versions", tags=["model-versions"])
api_router.include_router(store_events.router, prefix="/store-events", tags=["store-events"])
api_router.include_router(menu_aliases.router, prefix="/menu-aliases", tags=["menu-aliases"])