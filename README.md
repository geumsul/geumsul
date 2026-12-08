# 금술 (Geumsul)

머신러닝 기술을 이용하여 발주량을 자동 예측·생성하는 소상공인 재고관리 서비스

## 팀원
- 문승범 -
- 김동성 -
- 김우종 -
- 이준규 -

## 프로젝트 구조

```
geumsul/
├── apps/
│   ├── mobile/        # 모바일앱 (사장님용 - AI 발주 초안 승인)
│   └── admin-web/      # 관리자웹 (운영자용 대시보드)
├── ai-module/          # AI 학습모듈 (수요예측 / 이상 발주 탐지)
│   ├── data/           # raw / simulated / processed 데이터
│   ├── notebooks/       # EDA, 실험용 노트북
│   ├── src/             # ingestion / features / models / rules / inference
│   ├── api/             # 모델 서빙용 API
│   └── models/          # 학습된 모델 아티팩트
├── server/             # 백엔드 API (FastAPI) → server/README.md 참고
├── docs/               # API 스펙, DB 스키마, 아키텍처, 회의록
└── infra/              # 배포/인프라 (Docker, CI/CD 등)
```

## 로컬 개발 환경 (Docker)

Docker Desktop만 있으면 PostgreSQL + 백엔드 서버를 한 번에 띄울 수 있습니다. (레포 루트에서 실행)

```powershell
copy server\.env.example server\.env          # 처음 1번. JWT_SECRET_KEY 는 랜덤 값으로 변경
docker compose up -d --build                  # DB + 서버 + 프론트 실행 (코드 바꾼 뒤에도 이 명령으로 다시 빌드)
docker compose exec server alembic upgrade head   # DB 테이블 최신화
```

- **compose로 띄우면 `server/.env`의 DATABASE_URL과 상관없이 항상 로컬 DB를 사용합니다. 테스트 서버 DB(AWS RDS) 마이그레이션은 승범만 합니다.**
- DB: 로컬: Docker PostgreSQL / 테스트 서버: AWS RDS
- Swagger: http://localhost:8000/docs
- 프론트(사장님 웹): http://localhost
- 끄기: `docker compose down` (DB 데이터는 유지) / DB까지 초기화: `docker compose down -v`
- 서버 로그: `docker compose logs -f server`

## EC2 테스트 서버

EC2에서는 DB 컨테이너 대신 **AWS RDS**를 씁니다. `docker-compose.ec2.yml`을 겹쳐서 실행하면 db 컨테이너는 뜨지 않고, server가 RDS에 SSL(`sslmode=require`)로 연결합니다. (Docker Compose 2.24.4 이상 필요: `docker compose version`으로 확인)

### 1. 비밀값 파일 만들기 (EC2에서 처음 1번)

레포 루트에 `.env` 파일을 만들고 RDS 접속 주소를 넣습니다. 이 파일은 `.gitignore` 처리돼 있어 **커밋되지 않습니다. 절대 레포에 올리지 마세요.**

```bash
cd ~/geumsul                 # 레포 루트
nano .env                    # 아래 한 줄을 넣고 저장
chmod 600 .env               # 내 계정만 읽을 수 있게
```

```
RDS_DATABASE_URL=postgresql://<사용자>:<비밀번호>@<RDS 엔드포인트>:5432/<DB 이름>
```

- RDS 엔드포인트는 AWS 콘솔 → RDS → 데이터베이스 → 연결 & 보안에서 확인합니다.
- 비밀번호에 `@ : / ? #` 같은 특수문자가 있으면 URL 인코딩해야 합니다 (예: `@` → `%40`).
- `server/.env`도 있어야 합니다 (`JWT_SECRET_KEY`, `CORS_ORIGINS` 등). 여기의 `DATABASE_URL`은 무시됩니다.

### 2. 실행

```bash
docker compose -f docker-compose.yml -f docker-compose.ec2.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.ec2.yml exec server alembic upgrade head
```

- 위 과정(pull → build → 마이그레이션 → 재기동 → 헬스 체크)을 한 번에: `bash scripts/deploy_ec2.sh` ([사용법](docs/deploy-ec2.md))
- 매일 06:00 KST AI 예측·초안 자동 생성, 시연용 수동 실행: `bash scripts/run_daily_forecast.sh` ([설정·사용법](docs/deploy-ec2.md#매일-예측초안-자동-생성-scriptsrun_daily_forecastsh-149))
- `RDS_DATABASE_URL`이 없으면 실행되지 않고 에러로 멈춥니다.
- HTTPS (#153): Caddy가 80·443을 받아 프론트와 `/api`(server)로 나눠 보내고, 인증서를 자동 발급·갱신합니다 ([설정·확인](docs/deploy-ec2.md#https-caddy-153)). 프론트는 같은 주소의 `/api`를 부릅니다 (`.env`의 `FRONTEND_API_URL`은 지우는 게 기본)
- 프론트: https://orderfit.duckdns.org / API 문서: https://orderfit.duckdns.org/docs (비상용 http://43.202.249.225, 암호화 안 됨)
- `server/.env`의 `CORS_ORIGINS`에 `https://orderfit.duckdns.org`, `http://43.202.249.225`를 넣어 둡니다 (같은 주소 호출이라 필수는 아님)
- EC2 보안그룹 인바운드: 80, 443(TCP·UDP)을 엽니다. 8000은 닫습니다 (server는 EC2 안에서만 열림)
- RDS 보안그룹 인바운드에 5432 포트를 **EC2 보안그룹에서만** 허용해야 합니다.

## 핵심 AI 기술
- LightGBM / XGBoost 기반 수요예측
- 규칙 기반 발주 자동화 로직
- Isolation Forest 기반 이상 발주 패턴 탐지
- (추후) LSTM 등 딥러닝 고도화

## 데이터 소스
- 공공데이터포털 소상공인 상권정보 API
- 기상청 API
- KAMIS 식자재 가격 API
- 자체 설계 시뮬레이션 데이터 (판매/재고)

## 개발 규칙

### 브랜치
- `main` : 배포/발표용, 직접 push 금지 (PR로만 병합)
- `develop` : 개발 통합 브랜치
- `feat/<기능명>` : 기능 개발 (예: `feat/order-api`), `develop`에서 분기 → PR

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
- Python 버전: **3.12 이상** 통일
