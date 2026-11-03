"""v1 라우터 모음. 새 기능(예: 재고, 발주)을 만들면 여기에 include_router 한 줄 추가."""
from fastapi import APIRouter

from app.api.v1.endpoints import auth, health, users

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])

# 예시) 담당자가 추가할 부분
# api_router.include_router(products.router, prefix="/products", tags=["products"])
# api_router.include_router(orders.router,   prefix="/orders",   tags=["orders"])
