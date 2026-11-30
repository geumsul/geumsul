# 오더핏 백엔드 서버 이미지 (로컬 docker-compose / EC2 테스트 서버 공용)
FROM python:3.12-slim

# .pyc 파일을 만들지 않고, 로그를 버퍼 없이 바로 출력
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# requirements 먼저 복사 → 코드만 바뀌면 pip install 단계는 캐시 재사용
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# root 가 아닌 일반 계정으로 실행
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
