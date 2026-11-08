"""v1 라우터 모음. 새 기능(예: 재고, 발주)을 만들면 여기에 include_router 한 줄 추가."""
from fastapi import APIRouter

# 1. 기존 import 문 맨 끝에 products를 추가합니다.
from app.api.v1.endpoints import auth, health, users, products

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])

# 2. products 라우터의 주석(#)을 지워 활성화합니다.
api_router.include_router(products.router, prefix="/products", tags=["products"])

# 추후 작성할 orders 라우터는 그대로 둡니다.
# api_router.include_router(orders.router,   prefix="/orders",   tags=["orders"])