# 아키텍처

오더핏은 **사장님 웹 · API 서버 · AI 배치 · DB** 네 부분으로 이뤄져 있습니다. 모두 Docker 컨테이너로 실행하고, 테스트 서버는 AWS EC2 1대 + RDS입니다.

```
                    사장님 (브라우저)
                          │
                          ▼
┌───────────────────────────────────────┐
│ web: apps/owner-web (React + Vite)    │  frontend 컨테이너 (nginx, 80 포트)
└───────────────────────────────────────┘
                          │ REST /api/v1 (Bearer JWT)
                          ▼
┌───────────────────────────────────────┐        ┌──────────────────────┐
│ server: FastAPI (8000 포트)           │ ─────▶ │ Gemini API (선택)     │
│ endpoints → services → models         │        │ POS 메뉴 이름 추천    │
└───────────────────────────────────────┘        └──────────────────────┘
        ▲                         │ SQLAlchemy (psycopg3)
        │ X-Internal-Token        ▼
        │               ┌──────────────────────────────────────────┐
        │               │ DB: PostgreSQL                           │
        │               │ 로컬: db 컨테이너 / EC2: AWS RDS (SSL)  │
        │               └──────────────────────────────────────────┘
┌───────────────────────────────────────┐
│ ai-batch: ai-module (LightGBM)        │  매일 06:00 KST 에만 실행 (EC2 cron)
└───────────────────────────────────────┘
```

## 구성 요소 역할

| 구성 | 위치 | 역할 |
|---|---|---|
| **web** | `apps/owner-web` | 사장님 화면. 대시보드, 판매 업로드, 메뉴·품목·거래처, 재고, 발주 초안·발주, 매장 일정, 예측 성능. 빌드할 때 API 주소가 박힘 (`VITE_API_BASE_URL`) |
| **server** | `server/` | 인증(JWT), 매장 데이터 CRUD, 판매 업로드·재고 차감, **발주 초안 계산**(예측 → 재료 수요 → 추천 수량), 승인·입고, 메뉴 별칭 추천(Gemini → 실패 시 글자 유사도). 스키마는 Alembic |
| **ai-batch** | `ai-module/` (compose 서비스 `ai-batch`, `profiles: batch`) | 평소에는 꺼져 있다가 매일 배치 때만 실행. 서버에서 판매를 받아 글로벌 LightGBM 학습 → 7일 메뉴 수요 예측 → 적재용 JSON 저장 |
| **DB** | 로컬 `db` 컨테이너 / EC2는 **AWS RDS** | 사용자·매장·품목·메뉴·판매·재고·초안·발주·예측·모델 지표 저장 → [db-schema.md](db-schema.md) |
| **scripts** | `scripts/` | `deploy_ec2.sh`(배포), `run_daily_forecast.sh`(매일 배치) |

- 사장님 1명 = 매장 1개. 매장 데이터 API는 로그인한 사장님의 매장(`CurrentStore`)으로만 접근합니다.
- AI 배치처럼 사람이 아닌 호출은 내부 키(`X-Internal-Token`)를 씁니다: `GET /sales/daily`, `POST /forecasts/bulk`, `POST /model-versions/`

## 데이터 흐름 (사장님 하루)

```
1. 판매 업로드       POS 엑셀/CSV → 미리보기·열 고르기 → POST /sales/upload
                     메뉴 이름이 다르면 별칭 추천(Gemini/유사도) → 사장님 확인 → 별칭 저장
                     → sales 저장 + 레시피대로 재료 재고 차감 (inventory, inventory_logs)

2. 예측              (매일 06:00 배치) forecasts 에 메뉴별 7일 예측 적재

3. 발주 초안         POST /order-drafts/generate (배치가 자동 실행)
                     메뉴 수요 = 예측 (기록 14일 미만 메뉴는 콜드스타트 평균)
                              → 매장 일정 반영 (휴무 0 / 행사 × 배율 / 단체 주문 + 수량)
                     재료 수요 = 메뉴 수요 × 레시피
                     추천 수량 = 재료 수요 + 안전재고 − 현재 재고 − 입고 예정 → 묶음 단위 올림
                     → order_drafts / order_draft_items (+ 품목별 근거 explanation)

4. 확인·승인         사장님이 수량 수정 (order_draft_item_logs 에 이력)
                     → POST /order-drafts/{id}/approve → 거래처별 orders 생성

5. 입고              POST /orders/{id}/receive → 재고 반영 (한 번에 commit, 하나라도 실패하면 전체 취소)
```

## 매일 배치 흐름 (06:00 KST)

EC2 crontab `0 21 * * *` (UTC 21:00 = KST 06:00) → `scripts/run_daily_forecast.sh`

```
1/3 사전 검사       server 컨테이너 실행 중인지, 내부 키·데모 계정 파일 확인, 중복 실행 방지(flock)

2/3 ai-batch        docker compose --profile batch run --rm ai-batch  (python -m src.batch.daily_forecast)
                    ├─ 데모 사장님 로그인 → GET /stores/me, GET /menus/
                    ├─ GET /sales/daily (내부 키) → 최근 365일 메뉴별 일 판매
                    ├─ 가상 매장 판매 + 이 매장 실제 판매로 글로벌 LightGBM 학습
                    ├─ 오늘부터 7일 예측 (10%·90% 예측 구간, 기록 짧은 메뉴는 is_cold_start)
                    └─ 공유 볼륨에 daily_forecast.json 저장

3/3 server          python -m scripts.run_forecast_pipeline --file /forecast/daily_forecast.json
                    ├─ POST /forecasts/bulk (모델 menu_demand_lgbm_global, 고정 버전에 덮어씀)
                    └─ 데모 사장님 로그인 → POST /order-drafts/generate (발주 초안 생성)

기록                ~/orderfit-logs/runs.jsonl (실행마다 한 줄), forecast-YYYY-MM-DD.log
```

- 초안 계산에 쓰는 모델 이름은 서버 설정 `DRAFT_MODEL_NAME`(기본 `menu_demand_lgbm_global`)의 활성 버전입니다.
- 예측 성능 화면은 `GET /model-versions/`의 백테스트 지표를 보여줍니다. 기준선(`menu_demand_naive_lag7`)은 지표만 등록하고 예측은 적재하지 않습니다 (초안 계산에 섞이지 않게).
- 설정·문제 해결: [deploy-ec2.md](deploy-ec2.md), 모델 학습·검증: [ai-training.md](ai-training.md)

## 배포 구성

| 환경 | 실행 | DB | 프론트 데이터 |
|---|---|---|---|
| 로컬 | `docker compose up -d --build` | `db` 컨테이너 (PostgreSQL 16) | mock (기본값). 실제 서버는 `npm run dev` + `VITE_USE_MOCK=false` |
| EC2 테스트 서버 | `bash scripts/deploy_ec2.sh` (`docker-compose.ec2.yml` 겹쳐 실행) | AWS RDS (SSL) | 실제 서버 (`VITE_USE_MOCK=false`) |

- CI: `server/**` 변경 시 `pytest -q`(Python 3.12), `apps/owner-web/**` 변경 시 `tsc --noEmit` + `vite build`(Node 22)
