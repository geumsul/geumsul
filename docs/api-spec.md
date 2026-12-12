# API 명세

**상세 명세(요청·응답 형식, 에러, 직접 호출)는 서버 실행 후 Swagger에서 봅니다.**

- 로컬: http://localhost:8000/docs
- 테스트 서버: http://43.202.249.225:8000/docs
- 우측 상단 **Authorize**에 이메일/비밀번호를 넣으면 로그인 토큰이 자동으로 붙습니다.

이 문서는 주요 API를 그룹별로 정리한 목록입니다. 기준은 `server/app/api/v1/router.py`와 `endpoints/*`입니다.

## 공통 규칙

- 주소 앞에 모두 `/api/v1`이 붙습니다. (예: `GET /api/v1/stores/me`)
- **인증**
  - 사장님 API: `Authorization: Bearer <JWT>` (로그인으로 발급)
  - 내부 API(AI 배치용): `X-Internal-Token: <서버 .env 의 INTERNAL_API_TOKEN>`. 서버에 키가 없으면 503, 틀리면 401
- **매장 데이터**는 경로·바디로 `store_id`를 받지 않습니다. 로그인한 사장님의 매장(사장님 1명 = 매장 1개)을 서버가 찾습니다. 매장이 없으면 404
- 요청·응답 필드는 `snake_case`, 에러 메시지(`detail`)는 한국어
- 시각은 UTC(`timestamptz`), "오늘"·"이번 주"는 한국 시간(KST) 기준
- 수량은 소수 3자리까지, 금액은 원 단위 정수

## 그룹별 목록

인증 열: `-` 없음 / `사장님` Bearer JWT / `내부` X-Internal-Token

### 계정·매장

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| GET | `/health` | 서버 상태 | - |
| POST | `/auth/signup` | 회원가입 (JSON). 이메일 중복이면 409 | - |
| POST | `/auth/login` | 로그인 (OAuth2 form: `username`=이메일, `password`) → JWT | - |
| GET | `/users/me` | 내 정보 | 사장님 |
| POST | `/stores/` | 매장 등록 (1명당 1개, 이미 있으면 409) | 사장님 |
| GET · PUT | `/stores/me` | 내 매장 조회·수정 | 사장님 |

### 기준 정보 (품목·거래처·메뉴)

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| GET · POST | `/products/` | 품목 목록·등록 (`include_inactive=true`면 삭제된 품목 포함) | 사장님 |
| GET | `/products/options` | 품목 등록 화면 선택지 (단위, 카테고리) | - |
| GET · PUT · DELETE | `/products/{product_id}` | 품목 상세·수정·삭제(논리 삭제) | 사장님 |
| GET · POST | `/suppliers/` | 거래처 목록·등록 | 사장님 |
| GET · PUT · DELETE | `/suppliers/{supplier_id}` | 거래처 상세·수정·삭제 | 사장님 |
| GET · POST | `/menus/` | 메뉴 목록·등록 (레시피 함께 보낼 수 있음) | 사장님 |
| GET · PUT · DELETE | `/menus/{menu_id}` | 메뉴 상세·수정(레시피 보내면 전체 교체)·삭제 | 사장님 |

### 판매

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| POST | `/sales/upload/preview` | 업로드 전 미리보기: 열 이름 + 앞 5줄 + 자동으로 찾은 열. 저장 안 함 | 사장님 |
| POST | `/sales/upload` | `.csv`·`.xlsx` 판매 업로드 → 저장 + 레시피대로 재료 재고 차감. 재고 부족이면 `warnings` | 사장님 |
| GET | `/sales/uploads` | 업로드 이력 | 사장님 |
| GET | `/sales/` | 판매 기록 조회 | 사장님 |
| DELETE | `/sales/{sale_id}` | 판매 기록 삭제 (차감한 재고 되돌림) | 사장님 |
| GET | `/sales/daily` | 매장의 메뉴별 일 판매 (AI 배치용, `store_id` 직접 받음) | 내부 |

### 메뉴 별칭 (POS 메뉴 이름 매칭)

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| POST | `/menu-aliases/suggest` | POS 메뉴 이름 → 연결할 메뉴 추천 (Gemini, 실패하면 글자 유사도). 저장 안 함 | 사장님 |
| GET · POST | `/menu-aliases/` | 별칭 목록·저장 (사장님이 확인한 연결만) | 사장님 |
| DELETE | `/menu-aliases/{alias_id}` | 별칭 삭제 | 사장님 |

### 재고

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| GET | `/inventory/` | 현재 재고 | 사장님 |
| GET | `/inventory/logs` | 재고 변동 이력 | 사장님 |
| POST | `/inventory/receive` | 수동 입고 (발주 없이 직접) | 사장님 |
| POST | `/inventory/stocktake` | 재고 실사 (실제 수량으로 맞춤) | 사장님 |
| POST | `/inventory/adjust` | 폐기 (음수 수량) | 사장님 |

### 발주 초안·발주

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| POST | `/order-drafts/generate` | 예측(없으면 콜드스타트 대체 수요) + 매장 일정으로 발주 초안 생성 | 사장님 |
| GET | `/order-drafts/` | 초안 목록 | 사장님 |
| GET | `/order-drafts/{draft_id}` | 초안 상세 (품목별 근거 `explanation` 포함) | 사장님 |
| GET | `/order-drafts/{draft_id}/history` | 수량 수정 이력 | 사장님 |
| PATCH | `/order-drafts/{draft_id}/items/{item_id}` | 품목 수량 수정 (이력 기록) | 사장님 |
| POST | `/order-drafts/{draft_id}/approve` | 승인 → 거래처별 발주 생성 (거래처 미지정 품목이 있으면 거부) | 사장님 |
| POST | `/order-drafts/{draft_id}/reject` | 반려 | 사장님 |
| GET | `/orders/` | 발주 목록 | 사장님 |
| GET | `/orders/summary` | 한 달 발주 집계 (건수, 금액 합, 입고 대기) | 사장님 |
| GET | `/orders/{order_id}` | 발주 상세 | 사장님 |
| POST | `/orders/{order_id}/receive` | 입고 처리 (`ORDERED` → `DELIVERED`, 재고 반영) | 사장님 |

### 매장 일정

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| GET · POST | `/store-events/` | 일정 목록·등록 (단체 주문 / 행사 / 휴무) | 사장님 |
| DELETE | `/store-events/{event_id}` | 일정 삭제 | 사장님 |

### 대시보드·알림

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| GET | `/dashboard/summary` | 오늘 초안, 부족 품목, 이번 주 발주액, 최근 7일 매출 | 사장님 |
| GET | `/alerts/` | 알림 목록 | 사장님 |
| GET | `/alerts/unread-count` | 안 읽은 알림 수 | 사장님 |
| POST | `/alerts/read-all` | 모두 읽음 | 사장님 |
| PATCH | `/alerts/{alert_id}` | 알림 읽음 / 안 읽음 처리 | 사장님 |

### AI 예측·모델

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| POST | `/forecasts/bulk` | 한 매장의 예측 결과 한 번에 적재 (AI 배치) | 내부 |
| GET | `/forecasts/` | 내 매장 예측 조회 | 사장님 |
| POST | `/model-versions/` | 모델 지표만 등록 (예측 행 없음, 예: 기준선) | 내부 |
| GET | `/model-versions/` | 모델 버전·백테스트 지표 목록 (`name`으로 거르기). 예측 성능 화면용 | 사장님 |

### 개발·테스트용

| Method | 경로 | 설명 | 인증 |
|---|---|---|---|
| POST | `/order-drafts/dummy` | 화면 확인용 가짜 초안 (운영에서는 `/order-drafts/generate`) | 사장님 |
| POST | `/alerts/dummy` | 재고 부족 알림 가정 | 사장님 |
