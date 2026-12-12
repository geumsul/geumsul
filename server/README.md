# server — 오더핏 백엔드 (FastAPI)

> Docker로 DB + 서버를 한 번에 띄우는 방법, EC2 배포는 [루트 README](../README.md)를 보세요.
> 이 문서는 **서버를 내 PC에서 직접 실행·테스트**하는 방법과 서버 코드 구조를 다룹니다.

- 스택: FastAPI, SQLAlchemy, **PostgreSQL**(로컬: Docker / 테스트 서버: AWS RDS), **Alembic** 마이그레이션, JWT(pyjwt) + bcrypt
- Python **3.12 이상**
- 아래 명령은 모두 `server/` 폴더에서 실행합니다. (`pytest.ini`의 `pythonpath = .`, `.env`도 현재 폴더 기준)

## 1. 처음 세팅 (각자 1번만)

```powershell
cd server
python -m venv .venv
.venv\Scripts\activate            # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS / Linux: cp .env.example .env
```

- `.env`의 `JWT_SECRET_KEY`는 각자 랜덤 값으로 바꿉니다: `python -c "import secrets; print(secrets.token_hex(32))"`
- PyCharm: **설정 → Python 인터프리터 → 기존 인터프리터 추가 → `server/.venv/Scripts/python.exe`**

## 2. DB 준비 (Docker PostgreSQL)

DB만 Docker로 띄우고 서버는 내 PC에서 실행합니다. (레포 루트의 `docker-compose.yml`, DB 포트는 `127.0.0.1:5432`)

```powershell
docker compose up -d db           # 레포 루트에서 실행
```

`server/.env`의 DB 주소를 **localhost용**으로 바꿉니다. (`.env.example`의 "2)" 줄 주석 해제, "1)" 줄 주석 처리)

```
# DATABASE_URL=postgresql+psycopg://...@db:5432/geumsul          ← 1) 주석 처리
DATABASE_URL=postgresql+psycopg://...@localhost:5432/geumsul     ← 2) 주석 해제
```

- `postgresql://` / `postgres://`로 적어도 `config.py`가 자동으로 `postgresql+psycopg://`(psycopg3)로 바꿉니다.
- `DATABASE_URL`은 비밀번호가 들어 있으니 print·로그로 출력하지 않습니다.

## 3. 마이그레이션 + 서버 실행

```powershell
alembic upgrade head              # DB 테이블 최신화 (처음 1번 + 마이그레이션이 추가될 때마다)
uvicorn app.main:app --reload
```

- API 문서(Swagger): http://127.0.0.1:8000/docs — 우측 상단 **Authorize**에 이메일/비밀번호를 넣으면 토큰이 자동으로 붙습니다
- 헬스체크: http://127.0.0.1:8000/api/v1/health
- `alembic/env.py`는 `alembic.ini`가 아니라 `.env`의 `DATABASE_URL`을 읽습니다.
- 테이블은 **Alembic으로만** 만듭니다. 개발·운영 DB에 `create_all`을 쓰지 않습니다.

## 4. 테스트

```powershell
pytest                                            # 전체
pytest tests/test_orders.py                       # 파일 하나
pytest tests/test_auth.py::test_login_and_me      # 테스트 하나
```

- 테스트는 DB 서버가 필요 없습니다. 메모리 SQLite로 테스트마다 테이블을 새로 만듭니다 (`tests/conftest.py`).
- 공통 헬퍼(`tests/utils.py`): `auth_headers()`(가입+로그인), `owner_with_store()`(매장까지 등록된 사장님 헤더)
- CI(`.github/workflows/server-ci.yml`)가 `server/**`가 바뀐 push(main, develop)·PR에서 `pytest -q`를 돌립니다.

## 5. 데모 데이터 (선택)

```powershell
$env:DEMO_EMAIL="demo@example.com"; $env:DEMO_PASSWORD="..."; python -m scripts.seed_demo        # 데모 계정·매장·거래처·품목·메뉴·레시피 + 최근 14일 판매
$env:DEMO_EMAIL="demo@example.com"; $env:DEMO_PASSWORD="..."; python -m scripts.fill_demo_sales  # 판매 없는 날짜만 채우기
python -m scripts.seed_bulk --dry-run                                                             # 샘플 사장님 30명 예상 건수만 (DB 안 씀)
$env:SAMPLE_PASSWORD="..."; python -m scripts.seed_bulk                                           # sample01~30@example.com 매장 30곳 + 일정·별칭·알림·초안 수정
```

- 여러 번 실행해도 이미 있는 것은 건너뜁니다. 계정 정보는 환경변수나 인자로만 넘기고 코드에 적지 않습니다.
- 예측 파일 적재 + 초안 생성: `python -m scripts.run_forecast_pipeline --file forecast.json` (`--make-dummy forecast_dummy.json --days 7`로 더미 예측 파일 만들기. EC2에서는 `scripts/run_daily_forecast.sh`가 실행, [docs/deploy-ec2.md](../docs/deploy-ec2.md))

## 6. 폴더 구조

```
server/
├── app/
│   ├── main.py               # 앱 진입점 (미들웨어, /api/v1 라우터 등록)
│   ├── core/
│   │   ├── config.py         # 환경변수 (.env 읽기, settings 싱글톤)
│   │   └── security.py       # 비밀번호 해싱(bcrypt), JWT
│   ├── db/
│   │   ├── base.py           # ORM Base만 (모델 import 금지: 순환 import)
│   │   └── session.py        # DB 연결, get_db
│   ├── models/               # DB 테이블 (SQLAlchemy). 새 모델은 models/__init__.py 에 등록
│   ├── schemas/              # 요청/응답 형식 (Pydantic)
│   ├── services/             # 비즈니스 로직, DB 조회/저장
│   └── api/
│       ├── deps.py           # 공통 의존성 (DbSession, CurrentUser, CurrentStore)
│       └── v1/
│           ├── router.py     # 엔드포인트 라우터 모음
│           └── endpoints/    # 실제 API
├── alembic/versions/         # 마이그레이션 파일
├── scripts/                  # 데모 데이터, 예측 적재 파이프라인
├── tests/                    # pytest
├── requirements.txt
└── .env.example
```

**요청 흐름:** `endpoints` (요청 받기) → `services` (로직) → `models` (DB) → `schemas` (응답 형식)

- 매장 데이터를 다루는 API는 경로·바디로 `store_id`를 받지 않고 `CurrentStore`(로그인한 사장님의 매장)를 씁니다.
- 현재 API 목록: [docs/api-spec.md](../docs/api-spec.md) 또는 서버 실행 후 `/docs`
- DB 테이블: [docs/db-schema.md](../docs/db-schema.md)

## 7. 새 기능 추가하는 법 (예: `products`)

1. `app/models/product.py` — 테이블 정의
2. `app/models/__init__.py`에 import 추가 (**빠지면 autogenerate가 그 테이블을 drop하는 마이그레이션을 만듭니다**)
3. `alembic revision --autogenerate -m "add products"` → 생성된 파일 직접 검토 → `alembic upgrade head`
4. `app/schemas/product.py` — 요청/응답 스키마
5. `app/services/product_service.py` — 로직
6. `app/api/v1/endpoints/products.py` — 라우터
7. `app/api/v1/router.py`에 `include_router` 한 줄 추가
8. `tests/test_products.py` — 테스트
