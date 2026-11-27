# DB 스키마

> 기준: `server/app/models/*` + Alembic head `0bc5cb6c37a0` (2026-11-27 시점 코드)
> 실제 DB는 Supabase PostgreSQL. 스키마 변경은 **Alembic으로만** 합니다.

팀 DB 규칙과 다른 부분은 각 표에 **⚠️ 리팩터 예정**으로 표시하고, 맨 아래 [규칙과 다른 점](#규칙과-다른-점-리팩터-예정)에 모아 두었습니다.

## 테이블 관계

```
users 1 ── 1 stores                      (stores.owner_id, unique)
stores 1 ── N suppliers                  (FK 있음)
stores 1 ── N products / inventory / inventory_logs / sales
             / order_drafts / orders / alerts / order_draft_item_logs
                                         (store_id 컬럼만 있고 FK 없음 ⚠️)

products 1 ── N inventory, inventory_logs, sales,
               order_draft_items, order_items, order_draft_item_logs

order_drafts 1 ── N order_draft_items 1 ── N order_draft_item_logs
order_drafts 1 ── 0..1 orders            (orders.draft_id, unique)
orders 1 ── N order_items
```

## 공통

- 모든 테이블의 `id`: `integer` PK (자동 증가)
- 시각 컬럼: `timestamptz` (`DateTime(timezone=True)`)
- 모델 스타일: `users`, `stores`는 SQLAlchemy 2.0 `Mapped` 방식, 나머지는 `Column(...)` 방식
- 길이를 지정하지 않은 `String`은 PostgreSQL에서 길이 제한 없는 `varchar`가 됩니다

---

## users — 사용자 (사장님 / 운영자)

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| email | varchar(255) | N | | **unique**, 로그인 아이디 |
| hashed_password | varchar(255) | N | | bcrypt 해시. 응답 스키마에 노출 금지 |
| name | varchar(50) | N | | |
| role | enum `userrole` | N | `OWNER` | `OWNER`(사장님) / `ADMIN`(운영자). DB에는 이름(`OWNER`)으로 저장 ⚠️ native enum |
| is_active | boolean | N | true | false면 로그인 토큰 401 |
| created_at | timestamptz | N | `now()` (DB) | |

## stores — 매장

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| owner_id | integer | N | | FK → `users.id` **ON DELETE CASCADE**, **unique** (사장님 1명 = 매장 1개) |
| name | varchar(100) | N | | 매장명 |
| business_type | varchar(50) | Y | | 업종 (예: 한식, 카페) |
| address | varchar(255) | Y | | |
| operating_days | varchar(50) | Y | | 영업요일 (예: `"MON,TUE,WED"`) |
| created_at | timestamptz | N | `now()` (DB) | |

⚠️ `is_active` 없음 — 물리 삭제 방식

## suppliers — 거래처

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | FK → `stores.id` **ON DELETE CASCADE** |
| name | varchar | N | | 거래처명 (index) |
| contact_info | varchar | Y | | 연락처 |
| order_deadline | varchar | Y | | 발주 마감시간 (예: `"14:00"`) |
| min_order_quantity | integer | Y | 1 | 최소 주문 수량 ⚠️ integer |

## products — 품목

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | 매장 ⚠️ FK 없음 |
| supplier_id | integer | Y | | 거래처 ⚠️ FK 없음 |
| name | varchar | N | | 품목명 (index) |
| unit | varchar | Y | | 단위 (kg, box, ea) |
| safety_stock | integer | Y | 0 | 안전재고 ⚠️ integer |
| lead_time | integer | Y | 1 | 리드타임 (발주 후 도착까지 일수) |
| expiration_date | integer | Y | | 유통기한 **일수** (날짜 아님) |

⚠️ `is_active` 없음 — 물리 삭제 방식

## inventory — 현재 재고

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | ⚠️ FK 없음 |
| product_id | integer | N | | FK → `products.id` |
| quantity | integer | N | 0 | 현재 수량 ⚠️ integer |
| last_updated | timestamptz | Y | `now()` (앱), 수정 시 갱신 | |

⚠️ `(store_id, product_id)` unique 제약 없음 — 같은 품목 재고 행이 중복될 수 있음 (서비스 코드에서만 관리)

## inventory_logs — 재고 변동 이력

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | ⚠️ FK 없음 |
| product_id | integer | N | | FK → `products.id` |
| change_type | varchar | N | | `RECEIVE`(입고) / `ADJUST`(조정) / `DISCARD`(폐기) 등 |
| amount | integer | N | | 변동량 (+/-) |
| after_quantity | integer | N | | 변동 후 수량 |
| notes | varchar | Y | | 메모 |
| created_at | timestamptz | Y | `now()` (앱) | |

## sales — 판매

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | ⚠️ FK 없음 |
| product_id | integer | N | | FK → `products.id` |
| sale_date | date | N | | 판매 일자 (index) |
| quantity | integer | N | | 판매 수량 ⚠️ integer |
| revenue | integer | N | | 매출액 (원) |

`POST /sales/upload`(CSV)로 들어옵니다.

## order_drafts — AI 발주 초안

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | ⚠️ FK 없음 |
| status | varchar | Y | `PENDING` | `PENDING` / `APPROVED` / `REJECTED` |
| created_at | timestamptz | Y | `now()` (앱) | |

## order_draft_items — 초안 품목

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| draft_id | integer | N | | FK → `order_drafts.id` (DB에 ON DELETE 없음, ORM cascade로 삭제) |
| product_id | integer | N | | FK → `products.id` |
| suggested_quantity | integer | N | | AI 추천 수량 |
| adjusted_quantity | integer | Y | | 사장님이 고친 수량 (안 고쳤으면 NULL) |
| predict_reason | varchar | Y | | AI 예측 근거 |

## order_draft_item_logs — 초안 수량 수정 이력 (AI 피드백 학습용)

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | ⚠️ FK 없음 |
| draft_id | integer | N | | FK → `order_drafts.id` **ON DELETE CASCADE** |
| item_id | integer | N | | FK → `order_draft_items.id` **ON DELETE CASCADE** |
| product_id | integer | N | | FK → `products.id` |
| suggested_quantity | integer | N | | 수정 시점의 AI 추천 수량 |
| before_quantity | integer | N | | 수정 전 수량 (첫 수정이면 = 추천 수량) |
| after_quantity | integer | N | | 수정 후 수량 |
| changed_by | integer | Y | | FK → `users.id` **ON DELETE SET NULL** |
| created_at | timestamptz | N | `now()` (DB) | |

`PATCH /order-drafts/{id}/items/{item_id}` 호출마다 1행 쌓입니다.

## orders — 발주

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | ⚠️ FK 없음 |
| draft_id | integer | Y | | FK → `order_drafts.id` **ON DELETE SET NULL**, **unique** (한 초안으로 발주 1번만) |
| status | varchar | Y | `ORDERED` | `ORDERED`(발주완료) → `DELIVERED`(입고완료) |
| created_at | timestamptz | Y | `now()` (앱) | |

## order_items — 발주 품목

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| order_id | integer | N | | FK → `orders.id` (ORM cascade로 삭제) |
| product_id | integer | N | | FK → `products.id` |
| quantity | integer | N | | 확정 발주 수량 ⚠️ integer |

## alerts — 알림

| 컬럼 | 타입 | NULL | 기본값 | 설명 |
|---|---|---|---|---|
| id | integer | N | | PK |
| store_id | integer | N | | ⚠️ FK 없음 |
| alert_type | varchar | N | | `LOW_STOCK` / `SALES_SPIKE` / `NEW_DRAFT` 등 |
| message | varchar | N | | 알림 내용 |
| is_read | boolean | Y | false | 읽음 여부 |
| created_at | timestamptz | Y | `now()` (앱) | |

---

## 마이그레이션 이력

| 순서 | revision | 내용 |
|---|---|---|
| 1 | `a5dcb97f04a5` | 초기 스키마 (전체 테이블 생성) |
| 2 | `df87efaf1c1c` | `suppliers.store_id` 추가 (FK → stores) |
| 3 | `2ab0f0a8c57e` | `order_draft_item_logs` 테이블 추가 |
| 4 | `0bc5cb6c37a0` | `orders.draft_id` 추가 (unique, FK → order_drafts) — **현재 head** |

## 규칙과 다른 점 (리팩터 예정)

| 항목 | 팀 규칙 | 현재 코드 | 대상 |
|---|---|---|---|
| 수량 타입 | `numeric(12,3)` | `integer` | inventory, inventory_logs, sales, order_draft_items, order_items, order_draft_item_logs, products.safety_stock, suppliers.min_order_quantity |
| store_id FK | 매장 소유 최상위 테이블은 FK 필수 | FK 없음 | products, inventory, inventory_logs, sales, order_drafts, orders, alerts, order_draft_item_logs |
| products.supplier_id | FK | FK 없음 | products |
| 삭제 방식 | `is_active=false` (논리 삭제) | 물리 삭제 | stores, products |
| enum | `Enum(..., native_enum=False)` | native enum `userrole` | users.role |
| 상태값 | — | enum 없이 `varchar` | order_drafts.status, orders.status, inventory_logs.change_type, alerts.alert_type |
| 재고 중복 방지 | — | `(store_id, product_id)` unique 없음 | inventory |
