# 오더핏 (OrderFit)

> 판매 데이터로 메뉴 수요를 예측해 **AI 발주 초안**을 만들고, 사장님이 확인·승인하면 발주와 입고까지 이어지는 소상공인(카페) 재고관리 서비스

팀명: 금술 (Geumsul)

## 팀원
- 문승범 - PM·팀장, 서버/DB/배포
- 김동성 - 백엔드 API
- 김우종 - AI 모델
- 이준규 - 프론트

## 주요 기능

| 기능 | 설명 |
|---|---|
| POS 판매 업로드 | `.csv`·`.xlsx`(첫 시트) 업로드. 업로드 전 **미리보기**(열 이름 + 앞 5줄)에서 날짜·메뉴·수량 **열을 직접 고르기**. 저장하면 레시피대로 재료 재고 차감 (재고가 모자라도 저장하고 경고) |
| AI 메뉴 매칭 | POS 메뉴 이름이 오더핏 메뉴와 다르면 **Gemini가 연결할 메뉴를 추천** → 사장님이 확인한 것만 별칭으로 저장. Gemini 키가 없거나 실패하면 **글자 유사도**로 추천 |
| 매일 06시 자동 예측 | 매일 06:00 KST에 서버 판매로 LightGBM 학습 → 7일 메뉴 수요 예측 → 적재 → 발주 초안 생성 |
| 발주 초안 · 승인 · 입고 | 예측 수요 × 레시피 + 안전재고 − 현재 재고 − 입고 예정으로 추천 수량 계산. 사장님이 수량을 고쳐 승인하면 **거래처별 발주** 생성, 입고 처리하면 재고 반영 |
| 매장 일정 | 단체 주문(+수량)·행사(×배율)·휴무(0)를 입력하면 초안 수요에 반영하고, 초안 근거에 표시 |
| 콜드스타트 | 판매 기록이 14일 미만인 메뉴는 자기 최근 평균(없으면 같은 분류 평균)으로 수요를 대신 계산하고 근거에 표시 |
| 예측 성능 화면 | LightGBM·Prophet·기준선(지난주 같은 요일) 백테스트 지표(WAPE·MAE)와 실제 vs 예측 그래프 비교 |
| 그 외 | 대시보드(오늘 발주 초안·부족 품목·이번 주 발주액·최근 7일 매출), 품목·메뉴·레시피·거래처 관리, 재고 실사·조정, 알림 |

## 구조

```
[사장님 웹 apps/owner-web]  React + Vite
        │  REST (JWT)
        ▼
[서버 server]  FastAPI ─────────────▶ [DB] PostgreSQL (로컬: Docker / 테스트 서버: AWS RDS)
        ▲  내부 키(X-Internal-Token)
        │  판매 조회 · 예측 적재
[AI 배치 ai-module → ai-batch 컨테이너]  LightGBM 학습·예측 (매일 06:00 KST, EC2 cron)
```

```
geumsul/
├── apps/
│   ├── owner-web/      # 사장님 웹 (React + Vite + TypeScript)
│   ├── mobile/         # (예정) 모바일 앱
│   └── admin-web/      # (예정) 운영자 웹
├── server/             # 백엔드 API (FastAPI + SQLAlchemy + Alembic) → server/README.md
├── ai-module/          # 수요 예측 학습·비교·매일 배치 (ai-batch 컨테이너로 빌드) → docs/ai-training.md
├── scripts/            # EC2 배포(deploy_ec2.sh), 매일 배치(run_daily_forecast.sh)
├── docs/               # 아키텍처, API, DB 스키마, 배포, 연동 현황
├── docker-compose.yml      # 로컬: db + server + frontend (+ ai-batch)
└── docker-compose.ec2.yml  # EC2: db 대신 RDS 사용 (겹쳐서 실행)
```

자세한 구조와 데이터 흐름: [docs/architecture.md](docs/architecture.md)

## 문서

| 문서 | 내용 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 구성 요소 역할, 데이터 흐름, 매일 배치 흐름 |
| [docs/api-spec.md](docs/api-spec.md) | 주요 API 그룹 (상세는 서버 실행 후 `/docs` Swagger) |
| [docs/db-schema.md](docs/db-schema.md) | 테이블·컬럼·마이그레이션 이력 |
| [docs/deploy-ec2.md](docs/deploy-ec2.md) | EC2 배포, 매일 예측 배치, cron |
| [docs/ai-training.md](docs/ai-training.md) | 데이터, 피처, 검증, 모델 비교, 발주 시뮬레이션 |
| [docs/integration-status.md](docs/integration-status.md) | 화면별 프론트-백엔드 연동 현황 |

## 실행 방법 (로컬)

### 1. 서버 + DB (Docker)

Docker Desktop이 필요합니다. 레포 루트에서 실행합니다.

```powershell
copy server\.env.example server\.env              # 처음 1번. JWT_SECRET_KEY 는 랜덤 값으로 변경
docker compose up -d --build                      # DB + 서버 + 프론트 실행 (코드 바꾼 뒤에도 이 명령으로 다시 빌드)
docker compose exec server alembic upgrade head   # DB 테이블 최신화 (처음 1번 + 마이그레이션이 추가될 때마다)
```

- Swagger(API 문서): http://localhost:8000/docs
- compose로 띄우면 `server/.env`의 `DATABASE_URL`과 상관없이 항상 로컬 DB 컨테이너를 사용합니다. **테스트 서버 DB(AWS RDS) 마이그레이션은 승범만 합니다.**
- 끄기: `docker compose down` (DB 데이터는 유지) / DB까지 초기화: `docker compose down -v`
- 서버 로그: `docker compose logs -f server`
- AI 메뉴 추천(Gemini)을 쓰려면 `server/.env`에 `GEMINI_API_KEY`를 넣습니다. 없으면 글자 유사도로만 추천합니다.
- Docker 없이 서버만 실행하거나 테스트(`pytest`)하는 방법: [server/README.md](server/README.md)

### 2. 사장님 웹 (owner-web)

```powershell
cd apps\owner-web
npm install
copy .env.example .env.local      # 처음 1번. 로컬 서버에 붙이려면 VITE_USE_MOCK=false 로 변경
npm run dev                       # http://localhost:5173
```

- `VITE_USE_MOCK=true`(기본값)면 서버 없이 mock 데이터로 화면만 봅니다. `false`면 `VITE_API_BASE_URL`(기본 `http://localhost:8000`)로 요청합니다.
- `docker compose`로 띄운 프론트(http://localhost)도 기본은 mock 모드입니다. 실제 서버와 붙여 보려면 위 `npm run dev` 방식을 씁니다.
- 타입 검사 + 빌드: `npm run build` (CI와 같은 `tsc --noEmit` + `vite build`)

## EC2 테스트 서버 배포

EC2에서는 DB 컨테이너 대신 **AWS RDS**를 씁니다. `docker-compose.ec2.yml`을 겹쳐 실행하면 db 컨테이너는 뜨지 않고, server가 RDS에 SSL로 연결합니다. 프론트는 실제 서버 모드(`VITE_USE_MOCK=false`)로 빌드됩니다.

### 1. 비밀값 파일 (EC2에서 처음 1번)

레포 루트에 `.env`를 만들고 RDS 접속 주소를 넣습니다. `.gitignore` 처리돼 있어 커밋되지 않습니다. **절대 레포에 올리지 마세요.**

```bash
cd ~/geumsul
nano .env          # RDS_DATABASE_URL=postgresql://<사용자>:<비밀번호>@<RDS 엔드포인트>:5432/<DB 이름>
chmod 600 .env
```

- `server/.env`도 있어야 합니다 (`JWT_SECRET_KEY`, `CORS_ORIGINS`, `INTERNAL_API_TOKEN` 등). 여기의 `DATABASE_URL`은 무시됩니다.
- 비밀번호에 `@ : / ? #` 같은 특수문자가 있으면 URL 인코딩합니다 (예: `@` → `%40`).

### 2. 배포

```bash
bash scripts/deploy_ec2.sh     # git pull → 빌드(+ ai-batch) → alembic upgrade head → 재기동 → 헬스 체크
```

- 옵션과 문제 해결: [docs/deploy-ec2.md](docs/deploy-ec2.md)
- 프론트: http://43.202.249.225 / API: http://43.202.249.225:8000/docs
- 프론트가 부를 API 주소 기본값은 `http://43.202.249.225:8000`입니다. 바꾸려면 루트 `.env`에 `FRONTEND_API_URL=...`을 추가합니다.
- `server/.env`의 `CORS_ORIGINS`에 `http://43.202.249.225`가 있어야 합니다.
- EC2 보안그룹 인바운드 80·8000 포트, RDS 보안그룹 인바운드 5432 포트(**EC2 보안그룹에서만**)가 열려 있어야 합니다.

### 3. 매일 예측·초안 자동 생성 (06:00 KST)

```bash
bash scripts/run_daily_forecast.sh     # 수동 실행 (시연용). 서버가 떠 있어야 함
crontab -e                             # 매일 자동 실행 등록 (EC2 시간대 UTC 기준)
#   0 21 * * * bash /home/ubuntu/geumsul/scripts/run_daily_forecast.sh >/dev/null 2>&1
```

- **cron은 UTC 21:00 = KST 06:00** 입니다.
- 흐름: ai-batch 컨테이너가 서버 판매로 LightGBM 학습·7일 예측 → server 컨테이너가 예측 적재 + 발주 초안 생성
- 데모 사장님 계정은 레포 밖 `~/.orderfit-batch.env`(chmod 600)에, 내부 키는 `server/.env`의 `INTERNAL_API_TOKEN`을 씁니다.
- 실행 기록: `~/orderfit-logs/runs.jsonl`, 상세 로그: `~/orderfit-logs/forecast-YYYY-MM-DD.log`
- 자세한 설정: [docs/deploy-ec2.md](docs/deploy-ec2.md#매일-예측초안-자동-생성-scriptsrun_daily_forecastsh-149)

## AI

- **수요 예측**: 메뉴 분류별 일 판매량을 글로벌 **LightGBM**(요일·주말·날짜·월 등 달력 피처)으로 예측. 비교 대상은 **Prophet**(매장·분류별)과 **기준선**(지난주 같은 요일)
- **검증**: 7일 예측 × 4번 롤링 백테스트, 주 지표 WAPE
- **발주 계산**: 예측 수요를 레시피로 재료 수요로 바꾸고, 안전재고·현재 재고·입고 예정·묶음 단위를 반영하는 규칙 기반 계산
- **데이터**: Maven Roasters 카페 판매(공개 데이터), Kaggle 커피 자판기 판매, 실험용 날씨(Open-Meteo), 데모용 가상 매장 판매
- 자세한 내용: [docs/ai-training.md](docs/ai-training.md)

## 개발 규칙

### 브랜치
- `main`: 배포/발표용. 직접 push 금지 (develop에서 PR로만 병합)
- `develop`: 개발 통합 브랜치. 직접 push 금지
- 작업 브랜치: `{feat|fix|docs|refactor|infra}/{이슈번호}-{영문-설명}` (전부 소문자), `develop`에서 분기 → PR (base: develop)
- 이슈 1개 = 브랜치 1개 = PR 1개. PR 본문 첫 줄 `Closes #번호`

### 커밋 메시지
| 타입 | 용도 |
|---|---|
| `feat:` | 새 기능 |
| `fix:` | 버그 수정 |
| `docs:` | 문서 |
| `refactor:` | 리팩터링 |
| `test:` | 테스트 |
| `chore:` | 설정, 빌드, 기타 |

### 주의
- `.env`, `.venv/`, `.idea/`, `*.db` 는 절대 커밋하지 않기 (.gitignore 처리됨)
- DB 스키마 변경은 Alembic 마이그레이션으로만
- Python 버전: **3.12 이상**, Node **22**
