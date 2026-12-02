"""환경변수 설정. 값은 server/.env 에서 읽어온다."""
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "Geumsul API"
    ENV: str = "local"
    DEBUG: bool = True

    DATABASE_URL: str = "sqlite:///./geumsul.db"

    JWT_SECRET_KEY: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    # AI 배치 등 내부 호출용 키 (X-Internal-Token 헤더). 비어 있으면 내부 API(예측 적재)는 503 (#58)
    INTERNAL_API_TOKEN: str = ""

    @field_validator("DATABASE_URL")
    @classmethod
    def use_psycopg_driver(cls, v: str) -> str:
        # RDS 등에서 복사한 postgresql:// 주소를 그대로 넣어도 psycopg3 드라이버를 쓰도록 변환
        if v.startswith("postgresql://"):
            return v.replace("postgresql://", "postgresql+psycopg://", 1)
        if v.startswith("postgres://"):
            return v.replace("postgres://", "postgresql+psycopg://", 1)
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()