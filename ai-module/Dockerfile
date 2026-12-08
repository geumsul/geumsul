# 오더핏 AI 예측 배치 이미지 (#149). docker-compose 의 ai-batch 서비스 (profiles: batch)
# 평소엔 뜨지 않고 scripts/run_daily_forecast.sh 가 docker compose run --rm ai-batch <명령> 으로 한 번씩 실행한다
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# LightGBM 이 쓰는 OpenMP 런타임
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# requirements 먼저 복사 → 코드만 바뀌면 pip install 단계는 캐시 재사용
COPY requirements-batch.txt .
RUN pip install --no-cache-dir -r requirements-batch.txt

COPY . .

# root 가 아닌 일반 계정으로 실행. 예측 파일 폴더(data/simulated)는 공유 볼륨이라 이 계정 소유로 만들어 둔다
RUN useradd --create-home appuser \
    && mkdir -p data/simulated \
    && chown -R appuser data
USER appuser

CMD ["python", "-c", "print('ai-batch: docker compose --profile batch run --rm ai-batch <명령> 으로 실행하세요')"]
