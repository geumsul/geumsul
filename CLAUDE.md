# CLAUDE.md

**답변은 항상 한국어로 한다.** (질문·코드 리뷰·작업 보고 모두. 코드·명령어·커밋 메시지는 예외)

이 파일은 Claude Code(claude.ai/code)가 이 레포에서 작업할 때 참고하는 안내서입니다.

## 프로젝트 개요

소상공인 재고관리 서비스. 판매 데이터로 수요를 예측해 **AI 발주 초안**을 만들고, 사장님이 수량을 고쳐 승인하면 실제 발주로 이어집니다. 모노레포 구성:

- `server/`: FastAPI 백엔드.
- `apps/owner-web/`: 사장님용 웹 (React + Vite + Tailwind). `src/App.tsx`는 진입점(로그인 → 매장 등록 → 대시보드)이고 화면은 `src/pages/*`, API 호출은 `src/api/*`에 있습니다. `VITE_USE_MOCK=true`(기본값)면 mock 데이터, `false`면 실제 서버로 요청합니다 (EC2 배포는 `false`). API 연동 현황은 `docs/integration-status.md`.
- `ai-module/`: 수요예측 학습·비교(글로벌 LightGBM, 비교용 Prophet·기준선 naive_lag7)와 매일 예측 배치(`src/batch/daily_forecast.py`, compose 서비스 `ai-batch`). 학습 과정은 `docs/ai-training.md`.
- `apps/mobile/`, `apps/admin-web/`: 빈 폴더입니다.
- `docs/`: `integration-status.md`(프론트-백엔드 연동 현황표), `db-schema.md`(테이블·마이그레이션 이력), `api-spec.md`(주요 API 그룹, 상세는 Swagger `/docs`), `architecture.md`(구성·데이터 흐름·매일 배치), `deploy-ec2.md`(EC2 배포·cron), `ai-training.md`(AI 학습).
- `infra/`: 비어 있습니다.

코드 주석, docstring, API 에러 메시지(`detail`), 문서는 **한국어**로 씁니다.

## 서버 명령어

모두 `server/` 폴더에서 실행합니다. (`pytest.ini`가 `pythonpath = .`을 설정하고, `.env`도 현재 폴더 기준으로 읽기 때문입니다.) Python 3.12 이상.

```powershell
cd server
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env               # DATABASE_URL, JWT_SECRET_KEY 설정

alembic upgrade head                 # DB 테이블 최신화 (처음 1번 + 마이그레이션이 추가될 때마다)
uvicorn app.main:app --reload        # Swagger: http://127.0.0.1:8000/docs

pytest                                               # 전체 테스트
pytest tests/test_orders.py                          # 파일 하나
pytest tests/test_auth.py::test_login_and_me         # 테스트 하나
```

린터·포매터는 없습니다. CI(`.github/workflows/server-ci.yml`)는 `server/**`가 바뀐 push(main, develop)와 PR에서 Python 3.12로 `pytest -q`를 돌립니다. 프론트 CI(`.github/workflows/owner-web-ci.yml`)는 `apps/owner-web/**`가 바뀐 push(main, develop)와 PR에서 Node 22로 `tsc --noEmit` + `vite build`를 돌립니다.

## 서버 구조

요청 흐름: `api/v1/endpoints/*` (얇은 라우터) → `services/*_service.py` (비즈니스 로직 + DB 조회) → `models/*` (SQLAlchemy ORM). 응답 형식은 `schemas/*` (Pydantic, `from_attributes=True`)로 따로 정의해서 `hashed_password` 같은 필드가 밖으로 나가지 않게 합니다.

여러 파일을 봐야 알 수 있는 내용:

- **DB / 마이그레이션**: DB는 로컬: Docker PostgreSQL / 테스트 서버: AWS RDS이고 (EC2는 `docker-compose.ec2.yml`을 겹쳐 실행) 스키마는 **Alembic**으로 관리합니다 (`server/alembic/versions/`). `main.py`에서 `create_all`은 쓰지 않습니다. `alembic/env.py`는 `alembic.ini`가 아니라 `.env`의 `DATABASE_URL`을 읽습니다. `config.py`가 `postgresql://` / `postgres://` 주소를 자동으로 `postgresql+psycopg://`(psycopg3)로 바꿔줍니다. `DATABASE_URL`을 print/log 하지 마세요 (비밀번호 노출).
- **모델 등록**: 새 모델은 반드시 `app/models/__init__.py`에 import를 추가해야 합니다. 여기 없으면 Alembic autogenerate가 그 테이블을 **drop 하는 마이그레이션**을 만듭니다. `app/db/base.py`에는 `Base`만 두고 모델을 import하지 마세요 (순환 import).
- **모델 스타일이 섞여 있음**: `User`, `Store`, `Menu`, `MenuRecipe`, `ModelVersion`, `Forecast`, `SalesUpload`, `MenuAlias`는 SQLAlchemy 2.0 `Mapped`/`mapped_column` 방식, 나머지 모델은 예전 `Column(...)` 방식입니다. 매장 소유 테이블은 모두 `store_id`로 `stores.id`에 FK가 걸려 있습니다 (`suppliers`는 `ON DELETE CASCADE`, 나머지는 `RESTRICT`).
- **서비스 스타일**: 대부분 `XxxService` 클래스의 `@staticmethod`로 되어 있고 (`user_service`만 모듈 함수), 서비스 안에서 바로 `HTTPException`을 던집니다. 첫 인자로 `db: Session`, 그다음 `store_id`를 받습니다.
- **라우팅**: `app/api/v1/router.py`가 엔드포인트 라우터를 모으고, `main.py`가 `/api/v1` 아래에 붙입니다. 새 엔드포인트 모듈은 `include_router` 한 줄이 필요합니다.
- **의존성** (`app/api/deps.py`): 엔드포인트 인자로 `DbSession`, `CurrentUser`, `CurrentStore` 별칭을 씁니다.
  - `CurrentUser`: Bearer JWT를 풀어서(`sub` = user id) 유저를 찾고, 비활성 유저는 401.
  - `CurrentStore`: 로그인한 사장님의 매장 (사장님 1명 = 매장 1개, `stores.owner_id` unique). 매장이 없으면 404. **매장 데이터를 다루는 API는 경로/바디로 `store_id`를 받지 말고 `CurrentStore`의 `store.id`를 서비스에 넘깁니다.**
- **인증**: 로그인은 OAuth2 password **form** 방식(`username` = 이메일, `password`)이라 Swagger의 Authorize 버튼이 바로 동작합니다. 회원가입은 JSON. 비밀번호는 `bcrypt`를 직접 사용(passlib 없음), JWT는 `pyjwt`.
- **역할**: `UserRole.OWNER`(사장님, 기본값), `UserRole.ADMIN`(운영자).
- **설정**: `app/core/config.py`는 `pydantic-settings`로 `.env`를 읽고, import 시점에 `settings` 싱글톤을 만듭니다. 그래서 테스트는 `app`을 import하기 **전에** 환경변수를 설정합니다 (`tests/conftest.py`).
- **테스트**: `client` fixture가 `get_db`를 메모리 SQLite(`StaticPool`)로 바꾸고, 테스트마다 `create_all`/`drop_all`로 테이블을 새로 만듭니다 (Alembic 아님). 공통 헬퍼는 `tests/utils.py`: `auth_headers()`(가입+로그인), `owner_with_store()`(매장까지 등록된 사장님 헤더).
- **시간대**: DB 시각은 `DateTime(timezone=True)`. "오늘"·"이번 주" 계산은 `dashboard_service.today_kst()`처럼 한국 시간(KST) 기준입니다.

## 핵심 도메인 흐름

1. 발주 초안(`order_drafts`, 상태 `PENDING`/`APPROVED`/`REJECTED`): AI가 `suggested_quantity`를 넣고, 사장님이 `PATCH /order-drafts/{id}/items/{item_id}`로 `adjusted_quantity`를 고칩니다. 고칠 때마다 `order_draft_item_logs`에 이력이 쌓입니다 (AI 피드백 학습용).
2. 초안 승인(`POST /order-drafts/{id}/approve`) → `OrderService.create_order_from_draft`가 `orders`를 만듭니다 (`orders.draft_id` unique라서 중복 발주 방지). commit은 승인하는 쪽에서 한 번만 합니다.
3. 입고(`POST /orders/{id}/receive`, `ORDERED` → `DELIVERED`) → `InventoryService.apply_change(commit=False)`로 재고 반영 + `inventory_logs` 기록. 마지막에 한 번만 commit해서 하나라도 실패하면 전체 취소됩니다.
4. 판매는 `POST /sales/upload` (CSV), 대시보드는 `GET /dashboard/summary`, 알림은 `/alerts`.
5. AI 모듈이 아직 없어서 테스트용 더미 생성 API(`create_dummy_draft`, `create_dummy_alert`)가 있습니다.

## 기능 추가 순서

model → `app/models/__init__.py`에 등록 → `alembic revision --autogenerate -m "..."` 후 생성 파일 검토 → `alembic upgrade head` → schema → service → endpoint → `router.py`에 `include_router` → `tests/test_<feature>.py`

(`server/README.md`의 7번 항목도 이 순서와 같습니다.)

## Git 기본

- `.env`, `.venv/`, `.idea/`, `*.db`는 커밋하지 않습니다 (`.gitignore` 처리됨). 줄바꿈은 `.gitattributes`로 LF 통일.

---

# 팀 규칙

## 팀 / 역할
- 팀명: 금술(geumsul), 서비스명: 오더핏(OrderFit) — 소상공인 AI 자동발주 시스템
- 문승범: PM·팀장, 서버/DB/배포 · 김동성: 백엔드 API · 김우종: AI 모델 · 이준규: 프론트
- 사장님 화면은 웹(`apps/owner-web`) 먼저, 모바일 앱은 여유 있을 때

## Git 규칙 (반드시 지킬 것)
- main / develop에 직접 커밋·push 금지. develop에서 브랜치를 파서 작업하고 PR로 develop에 머지. main은 배포 시에만 develop에서 머지
- 작업 시작 전 git branch로 현재 브랜치를 확인하고 알려줄 것
- 이슈 1개 = 브랜치 1개 = PR 1개
- 브랜치명: {feat|fix|docs|refactor|infra}/{이슈번호}-{영문-설명} (전부 소문자. Windows는 대소문자를 구분하지 않아 `Docs/`와 `docs/`가 섞이면 브랜치가 꼬임)
- 이슈 제목: [BE|AI|FE|Docs|Infra] 기능 설명
- PR 제목: feat(be): 한글 설명 (관련 엔드포인트/함수) 또는 fix(be): ...
- PR 본문: 첫 줄 Closes #번호 + 변경사항 불릿 + 필요하면 "## 팀원 참고"
- 커밋 메시지는 영어로 (Windows PowerShell 5.1 한글 인코딩 문제) (현재 코드와 다름: 기존 커밋과 `README.md` 규칙은 한국어 메시지 기준)
- git add -A / git add . 금지. git status 확인 후 파일을 지정해서 add
- 커밋 전에 변경 요약을 보여주고 확인받을 것

## DB 규칙
- DB: 로컬: Docker PostgreSQL / 테스트 서버: AWS RDS. 스키마 설계 기준 문서: docs/db-schema.md (현재 코드와 다름: `config.py`의 `DATABASE_URL` 기본값은 아직 SQLite. `.env.example`은 Docker PostgreSQL 기준)
- 스키마 변경은 Alembic으로만. 개발/운영 DB에는 create_all 금지 (테스트의 in-memory SQLite는 예외). RDS에 SQL 클라이언트로 스키마 직접 수정 금지
- 새 모델은 app/models/__init__.py에 등록 (app/db/base.py에 import하면 순환 import 발생)
- 마이그레이션: alembic revision --autogenerate -m "설명" → 생성 파일 직접 검토 → alembic upgrade head
- 마이그레이션 체인을 새로 만들거나 기존 리비전 파일을 지우지 말 것. 체인이 꼬였으면 승범에게 먼저 말하기
- 마이그레이션 PR이 여러 개면 나중에 머지하는 PR이 머지 직전에 `down_revision`을 develop의 현재 head로 맞춘다 (CI가 `alembic heads`가 1개가 아니면 실패시킴)
- 부분 유니크 인덱스는 리비전 파일에 postgresql_where가 있는지 확인
- 수량 numeric(12,3), 금액 integer(원), float 금지
- 시각은 timestamptz(UTC). 매장·품목은 물리 삭제 대신 is_active=false (현재 코드는 물리 삭제 — 리팩터 예정)
- 신규 enum은 Enum(..., native_enum=False)
- 매장 소유 최상위 테이블(stores 하위의 products, suppliers, sales, orders 등)은 store_id FK를 가진다. 하위 항목(order_items 등)은 부모 테이블을 통해 매장에 연결. API는 항상 CurrentStore로 소유자 검증

## 보안
- .env, 키, DB 비밀번호는 커밋·출력 금지. 예시는 .env.example에만
- 로그인 실패 메시지는 계정 존재 여부를 드러내지 않게 통일 (회원가입 중복 409는 허용)

## 문서 규칙
- docs의 표는 바뀐 행만 수정한다. 표 전체 줄맞춤/공백 정리 금지 (PR 충돌 원인)

## 작업 흐름
이슈 → develop 최신화 후 브랜치 → 코드 수정 → pytest + Swagger(/docs) 확인 → git status 후 파일 지정 add → 커밋·push → PR(base: develop) → 머지 후 브랜치 삭제 → 배포 시 학교 AWS EC2에서 pull 후 재기동
- 작업을 시작하면 브랜치를 push하고 Draft PR(base: develop)을 먼저 연다 (누가 무엇을, 특히 어떤 마이그레이션을 작업 중인지 보이게)
- PR 머지 시 `docs/integration-status.md`(프론트-백엔드 연동 현황표)를 갱신한다. API나 화면 연결 상태가 바뀌는 PR이면 같은 PR에서 고친다

## 디버깅 순서
Network 탭(F12) → 서버 로그 → Swagger 재현 → 필요시 임시 상세 에러 노출로 원인 확정 → 정식 수정 후 원상복구
