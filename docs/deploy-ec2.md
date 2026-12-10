# EC2 배포 (scripts/deploy_ec2.sh)

EC2 테스트 서버에서 최신 코드를 받아 다시 띄우는 스크립트입니다 (#98). 처음 설정(`.env`, RDS, 보안그룹)은 README의 "EC2 테스트 서버"를 먼저 보세요.

## 사용법

```bash
cd ~/geumsul                  # 레포 루트 (다른 폴더에서 실행해도 레포 루트로 이동함)
bash scripts/deploy_ec2.sh
```

## 하는 일 (순서대로, 하나라도 실패하면 그 단계에서 멈춤)

| 단계 | 내용 |
|---|---|
| 1/7 git pull | `git pull --ff-only` (충돌 나면 멈춤). 받은 커밋 목록 출력 |
| 2/7 사전 검사 | `curl`, Docker Compose 2.24 이상, `server/.env`의 `INTERNAL_API_TOKEN`·`CORS_ORIGINS`, 루트 `.env`의 `RDS_DATABASE_URL` **존재 여부만** 확인 (값은 출력 안 함) |
| 3/7 build | `docker compose -f docker-compose.yml -f docker-compose.ec2.yml build` + AI 예측 배치 이미지 `--profile batch build ai-batch` (#149) |
| 4/7 alembic upgrade head | 새 이미지로 일회용 컨테이너를 띄워 RDS 마이그레이션. 실패하면 기존 서버는 그대로 둔 채 멈춤 |
| 5/7 alembic current | 현재 리비전 출력 (`... (head)` 이면 정상) |
| 6/7 up -d + 상태 확인 | `server`, `frontend` 컨테이너가 running 인지 확인 |
| 7/7 health check | `http://localhost:8000/api/v1/health` 가 응답할 때까지 최대 60초 대기 |

실패하면 이렇게 나옵니다.

```
❌ 실패: [2/7 사전 검사] server/.env 에 값을 넣어 주세요: INTERNAL_API_TOKEN (.env.example 참고)
```

## 비밀값

- `.env` 내용, `docker compose config`(환경변수가 펼쳐져 나옴), 서버 로그는 출력하지 않습니다.
- 서버가 안 뜨면 직접 확인: `docker compose -f docker-compose.yml -f docker-compose.ec2.yml logs --tail 50 server`

## 옵션 (환경변수)

| 변수 | 기본값 | 용도 |
|---|---|---|
| `SKIP_PULL=1` | `0` | pull 없이 지금 코드로 다시 배포 |
| `COMPOSE_FILES` | `docker-compose.yml docker-compose.ec2.yml` | 로컬 확인용: `COMPOSE_FILES=docker-compose.yml` (RDS 검사 생략) |
| `HEALTH_URL` | `http://localhost:8000/api/v1/health` | 헬스 체크 주소 |
| `HEALTH_RETRIES` | `30` | 헬스 체크 횟수 (2초 간격) |

예: `SKIP_PULL=1 bash scripts/deploy_ec2.sh`

# 매일 예측·초안 자동 생성 (scripts/run_daily_forecast.sh, #149)

매일 06:00 KST에 **AI 예측(ai-batch 컨테이너) → 예측 적재 → 데모 매장 발주 초안 생성**을 실행합니다. 서버(`deploy_ec2.sh`)가 떠 있어야 합니다.

## 처음 1번 설정

```bash
# 1) 데모 사장님 계정 (레포 밖, 커밋 안 됨)
cat > ~/.orderfit-batch.env <<'EOF'
DEMO_EMAIL=데모계정이메일
DEMO_PASSWORD=데모계정비밀번호
EOF
chmod 600 ~/.orderfit-batch.env

# 2) 손으로 1번 실행 → 웹에서 새 초안 확인
bash scripts/run_daily_forecast.sh

# 3) 매일 자동 실행 등록 (서버 시간대가 UTC면 21:00 UTC = 다음 날 06:00 KST)
timedatectl | grep "Time zone"
crontab -e
#   0 21 * * * bash /home/ubuntu/geumsul/scripts/run_daily_forecast.sh >/dev/null 2>&1
crontab -l
```

## 하는 일

| 단계 | 내용 |
|---|---|
| 1/3 사전 검사 | 중복 실행 방지(`flock`, 이미 실행 중이면 건너뜀), server 컨테이너 running, `server/.env`의 `INTERNAL_API_TOKEN`, `~/.orderfit-batch.env`의 `DEMO_EMAIL`·`DEMO_PASSWORD` **존재 여부만** 확인 |
| 2/3 AI 예측 | `docker compose --profile batch run --rm ai-batch python -m src.batch.daily_forecast` (#169): 데모 계정 로그인 → `/menus/` 이름→id → `/sales/daily`(내부 키) 최근 365일 판매 → 가상 매장 10곳 + 실제 판매로 LightGBM 학습 → 오늘부터 7일 예측 → 공유 볼륨 `forecast-data`에 `daily_forecast.json`. 어제 파일은 먼저 지움. 넘기는 환경변수: `ORDERFIT_SERVER`·`ORDERFIT_API_URL`(`http://server:8000`), `DEMO_EMAIL`·`DEMO_PASSWORD`·`INTERNAL_API_TOKEN` (`-e 이름`으로만 넘겨 값은 출력 안 됨) |
| 3/3 적재 + 초안 | server 컨테이너에서 `python -m scripts.run_forecast_pipeline --file /forecast/daily_forecast.json --print-summary-json`. 모델 버전은 `menu_demand_lgbm_global` / `calendar-v1` 고정이라 매일 같은 버전에 덮어씀 |

## 결과 확인

```bash
tail -n 3 ~/orderfit-logs/runs.jsonl               # 실행마다 한 줄
less ~/orderfit-logs/forecast-$(TZ=KST-9 date +%F).log   # 그날 전체 출력 (30일 지나면 삭제)
```

`runs.jsonl` 한 줄 예:

```json
{"started_at":"2026-12-10T06:00:01+09:00","finished_at":"2026-12-10T06:01:12+09:00","status":"success","success":true,"stage":"완료","forecast_count":42,"draft_count":1,"draft_id":31,"draft_created":true,"log":"forecast-2026-12-10.log"}
```

- `status`: `success` / `failed` / `skipped`(이미 실행 중), 실패하면 `stage`가 멈춘 단계
- `forecast_count`: 적재한 예측 행 수(새로 + 덮어씀), `draft_count`: 만들거나 갱신한 초안 수(0/1)

## 시연 때 수동 실행

```bash
bash scripts/run_daily_forecast.sh      # 언제든 다시 실행 가능. 같은 날이면 오늘 대기 초안을 갱신
```

화면에서는 발주 초안의 "AI 초안 새로 만들기" 버튼으로도 초안만 다시 계산할 수 있습니다 (예측은 그대로).

## 옵션 (환경변수)

| 변수 | 기본값 | 용도 |
|---|---|---|
| `COMPOSE_FILES` | `docker-compose.yml docker-compose.ec2.yml` | 로컬 확인용: `COMPOSE_FILES=docker-compose.yml` |
| `LOG_DIR` | `~/orderfit-logs` | 로그 폴더 |
| `BATCH_ENV_FILE` | `~/.orderfit-batch.env` | 데모 계정 파일 (`DEMO_STORE_ID`도 넣을 수 있음) |
| `AI_PREDICT_CMD` | `python -m src.batch.daily_forecast --out data/simulated/$FORECAST_FILE` | ai-batch 안에서 실행할 예측 명령 |
| `FORECAST_FILE` | `daily_forecast.json` | 예측 파일 이름 |
| `LOG_KEEP_DAYS` | `30` | 날짜별 로그 보관 일수 |

# 데모 매장 최근 판매 채우기 (server/scripts/fill_demo_sales.py, #151)

데모 매장(오더핏 베이커리 카페)에 **어제까지 최근 28일** 중 판매가 비어 있는 날짜만 메뉴별 일 판매를 채웁니다. 이미 판매가 있는 날짜는 건너뛰어서 여러 번 실행해도 중복되지 않습니다.

- 판매량: 데모 시드와 같은 평일 평균 × 요일 배수 × 변동(±15%, 날짜·메뉴마다 고정)
- **판매 기록만** 넣고 재고·업로드 이력은 건드리지 않습니다 (현재 재고와 오늘 초안 계산이 바뀌지 않게)
- 데모 계정 비밀번호를 확인하고, 매장 이름이 "오더핏 베이커리 카페"가 아니면 넣지 않습니다

```bash
cd ~/geumsul
set -a; . ~/.orderfit-batch.env; set +a        # DEMO_EMAIL, DEMO_PASSWORD (매일 예측 설정과 같은 파일)
docker compose -f docker-compose.yml -f docker-compose.ec2.yml run --rm -T \
  -e DEMO_EMAIL -e DEMO_PASSWORD server python -m scripts.fill_demo_sales
#   기간 바꾸기: ... python -m scripts.fill_demo_sales --days 60
#   오늘까지:   ... python -m scripts.fill_demo_sales --include-today
```

출력 예:

```
데모 판매 채우기 완료 — 매장 '오더핏 베이커리 카페', 기간 2026-11-11 ~ 2026-12-08
- 채운 날짜 15일, 판매 90행
- 이미 판매가 있어 건너뛴 날짜 13일
```