# server — 금솔 백엔드 (FastAPI)

## 1. 처음 세팅 (각자 1번만)

```bash
cd server

# 가상환경 생성 & 활성화
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

pip install -r requirements.txt

# 환경변수 파일 만들기 (.env 는 깃에 안 올라감)
copy .env.example .env          # Windows
# cp .env.example .env          # macOS / Linux
```

> PyCharm: **설정 → Python 인터프리터 → 기존 인터프리터 추가 → `server/.venv/Scripts/python.exe`**

## 2. 서버 실행

```bash
cd server
uvicorn app.main:app --reload
```

- API 문서(Swagger): http://127.0.0.1:8000/docs
- 헬스체크: http://127.0.0.1:8000/api/v1/health

## 3. 테스트

```bash
cd server
pytest
```

## 4. 폴더 구조

```
server/
├── app/
│   ├── main.py               # 앱 진입점 (미들웨어, 라우터 등록)
│   ├── core/
│   │   ├── config.py         # 환경변수 (.env 읽기)
│   │   └── security.py       # 비밀번호 해싱, JWT
│   ├── db/
│   │   ├── base.py           # ORM Base + 모델 등록
│   │   └── session.py        # DB 연결, get_db
│   ├── models/               # DB 테이블 (SQLAlchemy)
│   ├── schemas/              # 요청/응답 형식 (Pydantic)
│   ├── services/             # 비즈니스 로직, DB 조회/저장
│   └── api/
│       ├── deps.py           # 공통 의존성 (DB 세션, 로그인 유저)
│       └── v1/
│           ├── router.py     # v1 라우터 모음
│           └── endpoints/    # 실제 API (auth, users, health ...)
├── tests/                    # pytest
├── requirements.txt
└── .env.example
```

**요청 흐름:** `endpoints` (요청 받기) → `services` (로직) → `models` (DB) → `schemas` (응답 형식)

## 5. 현재 API

| Method | URL | 설명 | 인증 |
|---|---|---|---|
| GET | `/api/v1/health` | 서버 상태 | - |
| POST | `/api/v1/auth/signup` | 회원가입 (JSON: email, password, name) | - |
| POST | `/api/v1/auth/login` | 로그인 → JWT 발급 (form: username=이메일, password) | - |
| GET | `/api/v1/users/me` | 내 정보 | Bearer |

`/docs` 우측 상단 **Authorize** 버튼에 이메일/비밀번호를 넣으면 토큰이 자동으로 붙습니다.

## 6. 새 기능 추가하는 법 (예: 상품 `products`)

1. `app/models/product.py` — 테이블 정의
2. `app/db/base.py` 맨 아래에 `from app.models import product` 추가
3. `app/schemas/product.py` — 요청/응답 스키마
4. `app/services/product_service.py` — 로직
5. `app/api/v1/endpoints/products.py` — 라우터
6. `app/api/v1/router.py`에 `include_router` 한 줄 추가
7. `tests/test_products.py` — 테스트

## 7. 참고

- DB는 개발 편의상 **SQLite(`geumsul.db` 파일)** 로 시작합니다. 테이블 구조를 바꿨는데 에러가 나면 `geumsul.db`를 지우고 서버를 재시작하세요.
- 나중에 PostgreSQL 전환 + Alembic 마이그레이션 도입 예정.
