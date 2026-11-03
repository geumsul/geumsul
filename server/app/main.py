"""FastAPI 앱 진입점.

실행 (server 폴더에서):
    uvicorn app.main:app --reload
문서: http://127.0.0.1:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 개발 초기용: 서버 시작 시 테이블 자동 생성.
    # 스키마가 자주 바뀌기 시작하면 Alembic 마이그레이션으로 교체할 것.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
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
