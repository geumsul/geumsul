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
| 2/7 사전 검사 | `curl`, Docker Compose 2.24.4 이상, `server/.env`의 `INTERNAL_API_TOKEN`·`CORS_ORIGINS`, 루트 `.env`의 `RDS_DATABASE_URL` **존재 여부만** 확인 (값은 출력 안 함). 루트 `.env`에 `FRONTEND_API_URL`이 남아 있으면 경고 (#153) |
| 3/7 build | `docker compose -f docker-compose.yml -f docker-compose.ec2.yml build` + AI 예측 배치 이미지 `--profile batch build ai-batch` (#149) |
| 4/7 alembic upgrade head | 새 이미지로 일회용 컨테이너를 띄워 RDS 마이그레이션. 실패하면 기존 서버는 그대로 둔 채 멈춤 |
| 5/7 alembic current | 현재 리비전 출력 (`... (head)` 이면 정상) |
| 6/7 up -d + 상태 확인 | `server`, `frontend`, `caddy`(EC2, #153) 컨테이너가 running 인지 확인 |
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

# HTTPS (Caddy, #153)

`docker-compose.ec2.yml`의 **caddy** 컨테이너가 80·443을 받아서 `/api/*`·`/docs`·`/redoc`·`/openapi.json`은 server로, 나머지는 frontend로 보냅니다. 설정 파일은 `infra/caddy/Caddyfile`입니다.

| 주소 | 내용 |
|---|---|
| `https://orderfit.duckdns.org` | 기본 주소. Let's Encrypt 인증서를 Caddy가 **자동 발급·갱신** (`caddy-data` 볼륨에 저장) |
| `http://orderfit.duckdns.org` | `https://`로 자동 이동 |
| `http://43.202.249.225` | **비상용** IP 접속 (암호화 안 됨). 도메인·인증서 문제가 생겼을 때만. 발표 후 Caddyfile의 IP 블록 삭제 예정 |
| `:8000` | 외부에서 닫힘. EC2 안(`127.0.0.1:8000`)에서만 열림 (헬스 체크·내부용) |

- 프론트는 빌드할 때 API 주소를 `/`(같은 주소)로 받아서 지금 접속한 주소의 `/api`를 부릅니다. 도메인으로 들어오든 IP로 들어오든 CORS가 필요 없습니다.
- server는 Caddy가 보낸 `X-Forwarded-Proto`를 믿도록 `FORWARDED_ALLOW_IPS=*` (리다이렉트 주소가 `https://`로 나가게). 8000이 외부에 닫혀 있어서 안전합니다.

## 처음 1번 설정

1. **DuckDNS**: https://www.duckdns.org 에 로그인 → 서브도메인 `orderfit` 추가 → current ip에 EC2 탄력적 IP `43.202.249.225` 입력 → update ip
   ```bash
   getent hosts orderfit.duckdns.org      # 43.202.249.225 가 나와야 함 (EC2에서)
   ```
2. **EC2 보안그룹 인바운드**: 80(TCP), 443(TCP), 443(UDP, HTTP/3) 열기. **8000은 닫기**. 80은 인증서 발급(HTTP 확인)과 https 이동에 필요하므로 닫지 않습니다.
3. **루트 `.env`**: 예전 안내로 넣은 `FRONTEND_API_URL=http://...:8000`이 있으면 지웁니다 (8000이 닫혀서 API가 안 됨)
   ```bash
   grep -c '^FRONTEND_API_URL=' .env      # 0 이면 없음 (값은 안 보임)
   sed -i '/^FRONTEND_API_URL=/d' .env    # 있으면 삭제
   ```
4. **`server/.env`의 `CORS_ORIGINS`**에 `https://orderfit.duckdns.org,http://43.202.249.225`를 추가합니다 (같은 주소 호출이라 필수는 아니지만 다른 곳에서 부를 때 대비)
5. 배포: `bash scripts/deploy_ec2.sh` (caddy 컨테이너까지 확인)

## 확인

```bash
docker compose -f docker-compose.yml -f docker-compose.ec2.yml logs --tail 30 caddy   # "certificate obtained successfully" 가 보이면 발급 완료
curl -sI http://orderfit.duckdns.org | head -n 3            # 308 + Location: https://orderfit.duckdns.org/
curl -s https://orderfit.duckdns.org/api/v1/health          # 서버 응답
curl -sI https://orderfit.duckdns.org | head -n 1           # 200 (프론트)
curl -s -o /dev/null -w '%{http_code}\n' --max-time 3 http://43.202.249.225:8000/api/v1/health   # 내 PC에서: 응답 없음(000)이어야 함
```

브라우저에서 `https://orderfit.duckdns.org` → 로그인 → F12 Network 탭에서 API 요청이 `https://orderfit.duckdns.org/api/v1/...`로 나가는지 확인합니다.

## 문제가 생기면

- **인증서 발급 실패**: 도메인이 EC2 IP를 가리키는지(1번), 80·443이 열려 있는지(2번) 확인 후 `docker compose ... restart caddy`. Let's Encrypt는 실패가 반복되면 한동안 발급을 막으므로 원인을 고치고 다시 시도합니다.
- **`caddy-data` 볼륨은 지우지 않습니다** (인증서가 들어 있음. 지우면 다시 발급받고, 자주 지우면 발급 횟수 제한에 걸림).
- 급할 때는 비상용 `http://43.202.249.225`로 접속합니다.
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
| 2/3 AI 예측 | `docker compose --profile batch run --rm ai-batch …` → 공유 볼륨 `forecast-data`에 예측 파일. 어제 파일은 먼저 지움 |
| 3/3 적재 + 초안 | server 컨테이너에서 `python -m scripts.run_forecast_pipeline --file /forecast/… --print-summary-json` |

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
| `AI_PREDICT_CMD` | 가상 판매 생성 + `python -m src.models.predict_demo --model lgbm` | ai-batch 안에서 실행할 예측 명령 |
| `FORECAST_FILE` | `demo_forecast_lgbm.json` | 예측 파일 이름 |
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