"""FastAPI 앱 진입점.

실행 (server 폴더에서):
    alembic upgrade head          # DB 테이블 최신화 (처음 1번 + 마이그레이션 추가될 때마다)
    uvicorn app.main:app --reload
문서: http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings

# 테이블 생성/변경은 Alembic 으로만 한다. (create_all 사용 안 함)

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    debug=settings.DEBUG,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/", tags=["root"])
def root():
    return {"message": "Geumsul API is running", "docs": "/docs"}
from app.core.config import settings
print("현재 연결된 DB 주소는: ", settings.DATABASE_URL)