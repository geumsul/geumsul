# DB 스키마

> 기준: `server/app/models/*` + Alembic head `620d3987a4cf` (2026-12-12 시점 코드)
> 실제 DB는 PostgreSQL (로컬: Docker PostgreSQL / 테스트 서버: AWS RDS). 스키마 변경은 **Alembic으로만** 합니다.

팀 DB 규칙과 다른 부분은 각 표에 **⚠️ 리팩터 예정**으로 표시하고, 맨 아래 [규칙과 다른 점](#규칙과-다른-점-리팩터-예정)에 모아 두었습니다.

## 테이블 관계

```
users 1 ── 1 stores                      (stores.owner_id, unique)
stores 1 ── N suppliers                  (FK, ON DELETE CASCADE)
suppliers 1 ── N products               (products.supplier_id, FK, ON DELETE SET NULL, #65)
suppliers 1 ── N orders                 (orders.supplier_id, FK, ON DELETE SET NULL — 발주 시점 거래처, #80)
stores 1 ── N products / inventory / inventory_logs / sales / sales_uploads
             / order_drafts / orders / alerts / order_draft_item_logs
                                         (FK, ON DELETE RESTRICT — 데이터가 있는 매장은 삭제 불가)

products 1 ── N inventory, inventory_logs, sales,
               order_draft_items, order_items, order_draft_item_logs, menu_recipes

stores 1 ── N menus                      (FK, ON DELETE RESTRICT)
menus 1 ── N menu_recipes N ── 1 products (메뉴 1개당 재료 사용량)
menus 1 ── N sales                       (FK, ON DELETE RESTRICT — 메뉴 판매 기록, #29)

stores 1 ── N forecasts N ── 1 menus     (FK, ON DELETE RESTRICT — 메뉴 판매량 예측)
stores 1 ── N store_events               (FK, ON DELETE RESTRICT — 매장 일정: 단체 주문·행사·휴무, #141)
stores 1 ── N menu_aliases N ── 1 menus  (store FK RESTRICT, menu FK CASCADE — POS 메뉴 이름 별칭, #174)
model_versions 1 ── N forecasts          (FK, ON DELETE RESTRICT, model_versions 는 매장과 무관한 전역 테이블)

order_drafts 1 ── N order_draft_items 1 ── N order_draft_item_logs
order_drafts 1 ── N orders               (orders.draft_id — 승인 시 품목의 거래처별로 발주를 나눔, #65)
orders 1 ── N order_items
```

## 공통

- 모든 테이블의 `id`: `integer` PK (자동 증가)
- 시각 컬럼: `timestamptz` (`DateTime(timezone=True)`)
- 모델 스타일: `users`, `stores`, `menus`, `menu_recipes`, `model_versions`, `forecasts`, `sales_uploads`, `menu_aliases`는 SQLAlchemy 2.0 `Mapped` 방식, 나머지는 `Column(...)` 방식
- 길이를 지정하지 않은 `String`은 PostgreSQL에서 길이 제한 없는 `varchar`가 됩니다

---

## users — 사용자 (사장님 / 운영자)

| 컬럼            | 타입            | NULL | 기본값       | 설명                                                                            |
| --------------- | --------------- | ---- | ------------ | ------------------------------------------------------------------------------- |
| id              | integer         | N    |              | PK                                                                              |
| email           | varchar(255)    | N    |              | **unique**, 로그인 아이디                                                       |
| hashed_password | varchar(255)    | N    |              | bcrypt 해시. 응답 스키마에 노출 금지                                            |
| name            | varchar(50)     | N    |              |                                                                                 |
| role            | enum `userrole` | N    | `OWNER`      | `OWNER`(사장님) / `ADMIN`(운영자). DB에는 이름(`OWNER`)으로 저장 ⚠️ native enum |
| is_active       | boolean         | N    | true         | false면 로그인 토큰 401                                                         |
| created_at      | timestamptz     | N    | `now()` (DB) |                                                                                 |

## stores — 매장

| 컬럼           | 타입         | NULL | 기본값       | 설명                                                                      |
| -------------- | ------------ | ---- | ------------ | ------------------------------------------------------------------------- |
| id             | integer      | N    |              | PK                                                                        |
| owner_id       | integer      | N    |              | FK → `users.id` **ON DELETE CASCADE**, **unique** (사장님 1명 = 매장 1개) |
| name           | varchar(100) | N    |              | 매장명                                                                    |
| business_type  | varchar(50)  | Y    |              | 업종 (예: 한식, 카페)                                                     |
| address        | varchar(255) | Y    |              |                                                                           |
| operating_days | varchar(50)  | Y    |              | 영업요일 (예: `"MON,TUE,WED"`)                                            |
| created_at     | timestamptz  | N    | `now()` (DB) |                                                                           |

⚠️ `is_active` 없음 — 물리 삭제 방식

## suppliers — 거래처

| 컬럼               | 타입          | NULL | 기본값 | 설명                                   |
| ------------------ | ------------- | ---- | ------ | -------------------------------------- |
| id                 | integer       | N    |        | PK                                     |
| store_id           | integer       | N    |        | FK → `stores.id` **ON DELETE CASCADE** |
| name               | varchar       | N    |        | 거래처명 (index)                       |
| contact_info       | varchar       | Y    |        | 연락처                                 |
| order_deadline     | varchar       | Y    |        | 발주 마감시간 (예: `"14:00"`)          |
| min_order_quantity | numeric(12,3) | Y    | 1      | 최소 주문 수량                         |

## products — 품목

| 컬럼             | 타입                | NULL | 기본값    | 설명                                                                                                                    |
| ---------------- | ------------------- | ---- | --------- | ----------------------------------------------------------------------------------------------------------------------- |
| id               | integer             | N    |           | PK                                                                                                                      |
| store_id         | integer             | N    |           | 매장. FK → `stores.id` **ON DELETE RESTRICT**                                                                           |
| supplier_id      | integer             | Y    |           | 거래처. FK → `suppliers.id` **ON DELETE SET NULL** (#65, 거래처를 지우면 미지정)                                        |
| name             | varchar             | N    |           | 품목명 (index)                                                                                                          |
| unit             | varchar(10) + CHECK | Y    |           | 기본 단위 `g` / `ml` / `ea`(개). 재고·레시피 수량 기준 (native_enum=False)                                              |
| category         | varchar(20) + CHECK | Y    |           | `bean` 원두 / `dairy` 유제품 / `syrup` 시럽·소스 / `powder` 파우더 / `bakery` 베이커리 / `supply` 일회용품 / `etc` 기타 |
| unit_price       | integer             | Y    |           | 단가 (원) — 묶음 1개 가격                                                                                               |
| pack_size        | numeric(12,3)       | Y    |           | 묶음 1개에 든 기본 단위 수량 (예: 원두 1kg 봉지 → 1000)                                                                 |
| safety_stock     | numeric(12,3)       | Y    | 0         | 안전재고                                                                                                                |
| lead_time        | integer             | Y    | 1         | 리드타임 (발주 후 도착까지 일수)                                                                                        |
| order_cycle_days | smallint            | N    | 1 (DB)    | 발주주기 (일). 추천 수량 계산 기간 = `lead_time + order_cycle_days` (#65)                                               |
| expiration_date  | integer             | Y    |           | 유통기한 **일수** (날짜 아님)                                                                                           |
| is_active        | boolean             | N    | true (DB) | false = 삭제된 품목 (논리 삭제, #41)                                                                                    |

- `DELETE /products/{id}`는 `is_active=false`로만 바꿈 → 재고·재고 이력·판매·발주 이력은 그대로 보존 (물리 삭제하면 FK 위반 500)
- 삭제된 품목: 목록·재고 화면에서 숨김(`GET /products?include_inactive=true`면 포함), 상세·수정·삭제 404, 레시피에 추가 불가. 발주·판매 이력 조회에서는 그대로 보임

## menus — 메뉴 (카페)

| 컬럼       | 타입         | NULL | 기본값       | 설명                                         |
| ---------- | ------------ | ---- | ------------ | -------------------------------------------- |
| id         | integer      | N    |              | PK                                           |
| store_id   | integer      | N    |              | FK → `stores.id` **ON DELETE RESTRICT**      |
| name       | varchar(100) | N    |              | 메뉴명 (POS 메뉴 이름과 같게)                |
| category   | varchar(50)  | Y    |              | 분류 (예: 커피 / 논커피 / 디저트), 자유 입력 |
| price      | integer      | Y    |              | 판매가 (원)                                  |
| is_active  | boolean      | N    | true (DB)    | false = 삭제된 메뉴 (논리 삭제)              |
| created_at | timestamptz  | N    | `now()` (DB) |                                              |

- 부분 유니크 인덱스 `uq_menus_store_id_name_active`: `(store_id, name) WHERE is_active` — 판매 중인 메뉴끼리만 이름 중복 금지

## menu_recipes — 메뉴 레시피

| 컬럼       | 타입          | NULL | 기본값 | 설명                                                                                                   |
| ---------- | ------------- | ---- | ------ | ------------------------------------------------------------------------------------------------------ |
| id         | integer       | N    |        | PK                                                                                                     |
| menu_id    | integer       | N    |        | FK → `menus.id` **ON DELETE CASCADE**                                                                  |
| product_id | integer       | N    |        | FK → `products.id` **ON DELETE RESTRICT** (판매 중인 메뉴의 레시피에 쓰인 품목은 삭제 불가, API는 409) |
| quantity   | numeric(12,3) | N    |        | 메뉴 1개당 사용량 (품목 단위 기준, 예: 원두 18 g)                                                      |

- unique `(menu_id, product_id)`

## inventory — 현재 재고

| 컬럼         | 타입          | NULL | 기본값                     | 설명                                    |
| ------------ | ------------- | ---- | -------------------------- | --------------------------------------- |
| id           | integer       | N    |                            | PK                                      |
| store_id     | integer       | N    |                            | FK → `stores.id` **ON DELETE RESTRICT** |
| product_id   | integer       | N    |                            | FK → `products.id`                      |
| quantity     | numeric(12,3) | N    | 0                          | 현재 수량                               |
| last_updated | timestamptz   | Y    | `now()` (앱), 수정 시 갱신 |                                         |

⚠️ `(store_id, product_id)` unique 제약 없음 — 같은 품목 재고 행이 중복될 수 있음 (서비스 코드에서만 관리)

## inventory_logs — 재고 변동 이력

| 컬럼           | 타입          | NULL | 기본값       | 설명                                                  |
| -------------- | ------------- | ---- | ------------ | ----------------------------------------------------- |
| id             | integer       | N    |              | PK                                                    |
| store_id       | integer       | N    |              | FK → `stores.id` **ON DELETE RESTRICT**               |
| product_id     | integer       | N    |              | FK → `products.id`                                    |
| change_type    | varchar       | N    |              | `RECEIVE`(입고) / `ADJUST`(조정) / `DISCARD`(폐기) 등 |
| amount         | numeric(12,3) | N    |              | 변동량 (+/-)                                          |
| after_quantity | numeric(12,3) | N    |              | 변동 후 수량                                          |
| notes          | varchar       | Y    |              | 메모                                                  |
| created_at     | timestamptz   | Y    | `now()` (앱) |                                                       |

## sales — 판매

| 컬럼       | 타입          | NULL | 기본값 | 설명                                                                        |
| ---------- | ------------- | ---- | ------ | --------------------------------------------------------------------------- |
| id         | integer       | N    |        | PK                                                                          |
| store_id   | integer       | N    |        | FK → `stores.id` **ON DELETE RESTRICT**                                     |
| menu_id    | integer       | Y    |        | FK → `menus.id` **ON DELETE RESTRICT** (index). #29 이후 업로드는 항상 채움 |
| product_id | integer       | Y    |        | FK → `products.id`. 카페 전환 전 품목 기준 옛 데이터용 (새 업로드는 NULL)   |
| sale_date  | date          | N    |        | 판매 일자 (index)                                                           |
| quantity   | numeric(12,3) | N    |        | 판매 수량 (잔 수)                                                           |
| revenue    | integer       | N    |        | 매출액 (원)                                                                 |

`POST /sales/upload`(메뉴 판매 CSV: `판매일자,메뉴명,판매수량,판매금액`)로 들어옵니다.

- 하루·메뉴 1개당 1행. 같은 (메뉴, 날짜)를 다시 올리면 덮어쓰고, 재료 재고는 차이만큼만 반영
- 저장할 때 `menu_recipes`대로 재료 재고를 차감 (`inventory_logs`에 기록), 판매 삭제 시 되돌림
- downgrade(`b6e41d0c9a27` → 이전) 시 메뉴 기준 판매 행(`product_id IS NULL`)은 삭제됨 (데이터 손실)

## sales_uploads — 판매 CSV 업로드 이력

| 컬럼        | 타입         | NULL | 기본값       | 설명                                                                    |
| ----------- | ------------ | ---- | ------------ | ----------------------------------------------------------------------- |
| id          | integer      | N    |              | PK (index)                                                              |
| store_id    | integer      | N    |              | FK → `stores.id` **ON DELETE RESTRICT** (index)                         |
| file_name   | varchar(255) | N    |              | 올린 파일 이름 (경로 제거, 255자까지)                                   |
| saved       | boolean      | N    |              | true = 판매 저장 + 재고 차감 완료 / false = 잘못된 줄이 있어 저장 안 함 |
| total       | integer      | N    |              | 데이터 줄 수 (빈 줄 제외)                                               |
| success     | integer      | N    |              | 저장된 줄 수                                                            |
| failed      | integer      | N    |              | 잘못된 줄 수                                                            |
| uploaded_at | timestamptz  | N    | `now()` (DB) | 업로드 시각                                                             |

- `POST /sales/upload` 1번 = 1행. 저장하지 않은 업로드(`saved=false`)도 기록
- 헤더가 틀리거나 재고 부족으로 400이 난 요청은 기록하지 않음
- 조회: `GET /sales/uploads?limit=` (최신순)

## order_drafts — AI 발주 초안

| 컬럼       | 타입        | NULL | 기본값       | 설명                                    |
| ---------- | ----------- | ---- | ------------ | --------------------------------------- |
| id         | integer     | N    |              | PK                                      |
| store_id   | integer     | N    |              | FK → `stores.id` **ON DELETE RESTRICT** |
| status     | varchar     | Y    | `PENDING`    | `PENDING` / `APPROVED` / `REJECTED` / `EXPIRED`(만료, #79) |
| created_at | timestamptz | Y    | `now()` (앱) |                                         |

- 부분 유니크 인덱스 `uq_order_drafts_store_pending`: `(store_id) WHERE status = 'PENDING'` — 매장당 대기 초안 1개. 새 초안을 만들 때 이전 날짜 대기 초안은 `EXPIRED` (#79)

## order_draft_items — 초안 품목

| 컬럼               | 타입          | NULL | 기본값 | 설명                                                             |
| ------------------ | ------------- | ---- | ------ | ---------------------------------------------------------------- |
| id                 | integer       | N    |        | PK                                                               |
| draft_id           | integer       | N    |        | FK → `order_drafts.id` (DB에 ON DELETE 없음, ORM cascade로 삭제) |
| product_id         | integer       | N    |        | FK → `products.id`                                               |
| suggested_quantity | numeric(12,3) | N    |        | AI 추천 수량                                                     |
| adjusted_quantity  | numeric(12,3) | Y    |        | 사장님이 고친 수량 (안 고쳤으면 NULL)                            |
| adjusted_base_quantity     | numeric(12,3) | Y    |        | 사장님이 고칠 때의 추천 수량. 재생성 때 새 추천과 다르면 수정값 초기화 (#78) |
| previous_adjusted_quantity | numeric(12,3) | Y    |        | 재생성으로 초기화된 사장님 수정값 (화면 알림용, 다시 고치면 NULL) (#78)      |
| forecast_qty       | numeric(12,3) | Y    |        | 계산 근거: 기간 내 예측 재료 수요 (#65)                          |
| current_stock      | numeric(12,3) | Y    |        | 계산 근거: 초안 만들 때 현재 재고 (#65)                          |
| incoming_qty       | numeric(12,3) | Y    |        | 계산 근거: 입고 예정 = ORDERED 발주 수량 합 (#65)                |
| safety_stock       | numeric(12,3) | Y    |        | 계산 근거: 초안 만들 때 안전재고 (#65)                           |
| explanation        | jsonb         | Y    |        | 예측 근거 (`predict_reason` 대체, #65). 아래 형식                |

- `POST /order-drafts/generate`(#65)로 만들 때 채움. 더미 초안·#65 이전 초안은 근거 컬럼이 NULL
- 추천 수량(`suggested_quantity`) = 묶음 단위로 올림(max(0, `forecast_qty` + `safety_stock` − `current_stock` − `incoming_qty`))
- `explanation` 형식: `{"factors": [{"feature": "menu:아메리카노", "label": "아메리카노 예측 60개 (3일)", "effect": 1080}], "cold_start": false}`
  - `effect`: 추천 수량에 준 영향 (+ 늘림 / − 줄임, 재료 단위). `cold_start`: 판매 이력이 부족해 대체 방식으로 예측한 메뉴가 섞였으면 true
- 마이그레이션 때 기존 `predict_reason` 문자열은 `factors[0].label`로 옮김

## order_draft_item_logs — 초안 수량 수정 이력 (AI 피드백 학습용)

| 컬럼               | 타입          | NULL | 기본값       | 설명                                              |
| ------------------ | ------------- | ---- | ------------ | ------------------------------------------------- |
| id                 | integer       | N    |              | PK                                                |
| store_id           | integer       | N    |              | FK → `stores.id` **ON DELETE RESTRICT**           |
| draft_id           | integer       | N    |              | FK → `order_drafts.id` **ON DELETE CASCADE**      |
| item_id            | integer       | Y    |              | FK → `order_draft_items.id` **ON DELETE SET NULL** (재생성으로 품목이 지워져도 이력은 남음, PR #76) |
| product_id         | integer       | N    |              | FK → `products.id`                                |
| suggested_quantity | numeric(12,3) | N    |              | 수정 시점의 AI 추천 수량                          |
| before_quantity    | numeric(12,3) | N    |              | 수정 전 수량 (첫 수정이면 = 추천 수량)            |
| after_quantity     | numeric(12,3) | N    |              | 수정 후 수량                                      |
| changed_by         | integer       | Y    |              | FK → `users.id` **ON DELETE SET NULL**            |
| change_type        | varchar(20) + CHECK | N | `OWNER_EDIT` (DB) | `OWNER_EDIT` 사장님 수정 / `REGENERATE_RESET` 재생성 때 서버가 수정값 초기화 (changed_by NULL, 학습에서 제외) (#78) |
| created_at         | timestamptz   | N    | `now()` (DB) |                                                   |

`PATCH /order-drafts/{id}/items/{item_id}` 호출마다 1행(`OWNER_EDIT`), 재생성으로 수정값을 초기화할 때 1행(`REGENERATE_RESET`) 쌓입니다.

## orders — 발주

승인할 때 품목의 거래처별로 나눠 만든다 (#65). 발주할 품목 중 거래처가 없는 게 있으면 승인 400 (PR #76). 중복 승인은 초안 상태로 막고 409.
발주의 거래처는 승인 시점 값을 `supplier_id`·`supplier_name`에 저장하고, 조회도 저장값을 쓴다 (#80). 품목의 거래처를 바꾸거나 거래처 이름을 바꿔도 과거 발주 표시는 그대로.

| 컬럼       | 타입        | NULL | 기본값       | 설명                                                                                                          |
| ---------- | ----------- | ---- | ------------ | ------------------------------------------------------------------------------------------------------------- |
| id         | integer     | N    |              | PK                                                                                                            |
| store_id   | integer     | N    |              | FK → `stores.id` **ON DELETE RESTRICT**                                                                       |
| draft_id   | integer     | Y    |              | FK → `order_drafts.id` **ON DELETE SET NULL** (index). #65부터 unique 아님 — 초안 1개 → 거래처별 발주 여러 건 |
| supplier_id   | integer     | Y    |              | FK → `suppliers.id` **ON DELETE SET NULL** (index). 발주 시점 거래처 (#80)                                    |
| supplier_name | varchar     | Y    |              | 발주 시점 거래처명 스냅샷 (#80). 거래처를 삭제해도 남음                                                       |
| status     | varchar     | Y    | `ORDERED`    | `ORDERED`(발주완료) → `DELIVERED`(입고완료)                                                                   |
| created_at | timestamptz | Y    | `now()` (앱) |                                                                                                               |

- 마이그레이션 때 기존 발주는 품목들의 거래처가 모두 같은 1곳일 때만 채움. 거래처가 섞여 있던 발주(#65 이전)는 둘 다 NULL → 응답에서 발주 거래처는 `null`, 품목 행은 품목의 현재 거래처

## order_items — 발주 품목

| 컬럼       | 타입          | NULL | 기본값 | 설명                                  |
| ---------- | ------------- | ---- | ------ | ------------------------------------- |
| id         | integer       | N    |        | PK                                    |
| order_id   | integer       | N    |        | FK → `orders.id` (ORM cascade로 삭제) |
| product_id | integer       | N    |        | FK → `products.id`                    |
| quantity   | numeric(12,3) | N    |        | 확정 발주 수량                        |
| lead_time  | integer       | Y    |        | 발주 시점 품목 리드타임(일) 스냅샷 (#121). 입고 예정일 = 발주일 + 이 값. #121 이전 발주는 NULL → 품목의 현재 리드타임 |

## alerts — 알림

| 컬럼       | 타입        | NULL | 기본값       | 설명                                         |
| ---------- | ----------- | ---- | ------------ | -------------------------------------------- |
| id         | integer     | N    |              | PK                                           |
| store_id   | integer     | N    |              | FK → `stores.id` **ON DELETE RESTRICT**      |
| alert_type | varchar     | N    |              | `LOW_STOCK` / `SALES_SPIKE` / `NEW_DRAFT` 등 |
| message    | varchar     | N    |              | 알림 내용                                    |
| is_read    | boolean     | Y    | false        | 읽음 여부                                    |
| created_at | timestamptz | Y    | `now()` (앱) |                                              |

## model_versions — AI 모델 버전

| 컬럼       | 타입        | NULL | 기본값       | 설명                                          |
| ---------- | ----------- | ---- | ------------ | --------------------------------------------- |
| id         | integer     | N    |              | PK                                            |
| name       | varchar(50) | N    |              | 모델 종류 (예: `menu_demand`)                 |
| version    | varchar(50) | N    |              | 버전 (예: `2026.12.01`)                       |
| algorithm  | varchar(50) | N    |              | 알고리즘 (예: `prophet`, `lightgbm`)          |
| metrics    | jsonb       | Y    |              | 평가 지표 (예: `{"mape": 0.18, "rmse": 4.2}`) |
| is_active  | boolean     | N    | false (DB)   | 지금 쓰는 버전이면 true                       |
| trained_at | timestamptz | Y    |              | 학습 시각                                     |
| created_at | timestamptz | N    | `now()` (DB) |                                               |

- unique `(name, version)`
- 부분 유니크 인덱스 `uq_model_versions_name_active`: `(name) WHERE is_active` — 모델 종류별 활성 버전은 1개만
- 매장과 무관한 전역 테이블이라 `store_id` 없음

## forecasts — 메뉴 판매량 예측

| 컬럼             | 타입          | NULL | 기본값       | 설명                                                      |
| ---------------- | ------------- | ---- | ------------ | --------------------------------------------------------- |
| id               | integer       | N    |              | PK                                                        |
| store_id         | integer       | N    |              | FK → `stores.id` **ON DELETE RESTRICT**                   |
| menu_id          | integer       | N    |              | FK → `menus.id` **ON DELETE RESTRICT** (메뉴는 논리 삭제) |
| model_version_id | integer       | N    |              | FK → `model_versions.id` **ON DELETE RESTRICT** (index)   |
| target_date      | date          | N    |              | 예측 대상 날짜 (AI 출력의 `ds`)                           |
| predicted_qty    | numeric(12,3) | N    |              | 예측 판매량 (AI 출력의 `predicted_qty`)                   |
| lower_qty        | numeric(12,3) | Y    |              | 예측 하한 (콜드 스타트면 NULL 가능)                       |
| upper_qty        | numeric(12,3) | Y    |              | 예측 상한                                                 |
| is_cold_start    | boolean       | N    | false (DB)   | 판매 이력이 부족해 대체 방식으로 예측했으면 true          |
| generated_at     | timestamptz   | N    | `now()` (DB) | 예측 생성 시각                                            |

- unique `(menu_id, target_date, model_version_id)` — 같은 메뉴·날짜·모델 버전으로 다시 예측하면 덮어씀 (upsert 기준)
- index `(store_id, target_date)` — 매장의 기간별 예측 조회
- 재료 수요는 `forecasts.predicted_qty × menu_recipes.quantity`로 환산


## store_events — 매장 일정 (#141)

| 컬럼       | 타입                | NULL | 기본값       | 설명                                                              |
| ---------- | ------------------- | ---- | ------------ | ----------------------------------------------------------------- |
| id         | integer             | N    |              | PK                                                                |
| store_id   | integer             | N    |              | FK → `stores.id` **ON DELETE RESTRICT**                           |
| event_date | date                | N    |              | 일정 날짜                                                         |
| event_type | varchar(20) + CHECK | N    |              | `GROUP_ORDER` 단체 주문 / `EVENT` 행사 / `CLOSED` 휴무            |
| category   | varchar(50)         | Y    |              | 메뉴 분류(`menus.category`). 휴무는 NULL                          |
| quantity   | numeric(12,3)       | Y    |              | 단체 주문 수량 (메뉴 개수, > 0)                                   |
| multiplier | numeric(6,3)        | Y    |              | 행사 배율 (> 0)                                                   |
| memo       | varchar(200)        | Y    |              | 메모                                                              |
| created_at | timestamptz         | N    | `now()` (DB) |                                                                   |

- index `(store_id, event_date)` — 초안 생성 때 기간 내 일정 조회
- 초안 반영 순서: 휴무(그날 예측 0) → 행사(× 배율, 같은 날·분류는 곱함) → 단체 주문(+ 수량, 분류 안 메뉴에 예측 비율대로, 예측 없으면 똑같이)

## menu_aliases — POS 메뉴 이름 별칭 (#174)

POS에 찍히는 메뉴 이름(예: "아이스 아메리카노")을 오더핏 메뉴(예: "에스프레소 음료")에 연결합니다. 판매 업로드 때 메뉴명이 정확히 일치하지 않으면 별칭으로 찾습니다. **사장님이 확인한 연결만 저장**하고, AI 추천(`POST /menu-aliases/suggest`)은 자동 저장하지 않습니다.

| 컬럼       | 타입         | NULL | 기본값       | 설명                                                    |
| ---------- | ------------ | ---- | ------------ | ------------------------------------------------------- |
| id         | integer      | N    |              | PK                                                      |
| store_id   | integer      | N    |              | FK → `stores.id` **ON DELETE RESTRICT**                 |
| menu_id    | integer      | N    |              | FK → `menus.id` **ON DELETE CASCADE**                   |
| alias      | varchar(100) | N    |              | 사장님이 본 이름 그대로 (앞뒤 공백만 제거)              |
| alias_key  | varchar(100) | N    |              | 비교용 키 (앞뒤 공백 제거 + 대소문자 무시)              |
| created_at | timestamptz  | N    | `now()` (DB) |                                                         |

- unique `uq_menu_aliases_store_id_alias_key`: `(store_id, alias_key)` — 매장 안에서 같은 별칭은 1개 (`"Americano "`와 `"americano"`는 같은 별칭)
- index `store_id`, `menu_id`
- 메뉴가 판매 중지(`is_active=false`)되면 그 별칭은 업로드 매칭에 쓰지 않습니다

---

## 마이그레이션 이력

| 순서 | revision       | 내용                                                                                                                                                                          |
| ---- | -------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | `a5dcb97f04a5` | 초기 스키마 (전체 테이블 생성)                                                                                                                                                |
| 2    | `df87efaf1c1c` | `suppliers.store_id` 추가 (FK → stores)                                                                                                                                       |
| 3    | `2ab0f0a8c57e` | `order_draft_item_logs` 테이블 추가                                                                                                                                           |
| 4    | `0bc5cb6c37a0` | `orders.draft_id` 추가 (unique, FK → order_drafts)                                                                                                                            |
| 5    | `5371f5788c17` | 수량 컬럼 12개 integer → `numeric(12,3)` (downgrade 시 소수점 반올림 손실)                                                                                                    |
| 6    | `d8b2bb64c1b7` | 매장 소유 테이블 8개 `store_id` FK 추가 (ON DELETE RESTRICT, 고아 행 있으면 실패)                                                                                             |
| 7    | `369a2ff64e42` | `menus`, `menu_recipes` 추가 (#28)                                                                                                                                            |
| 8    | `7de57870f855` | `model_versions`, `forecasts` 추가 (#36)                                                                                                                                      |
| 9    | `071d03741276` | `products`에 `unit` 제한(g/ml/ea), `category`, `unit_price`, `pack_size` 추가 (#30)                                                                                           |
| 10   | `279cb109eafe` | `menus.category` 추가 (#57)                                                                                                                                                   |
| 11   | `b6e41d0c9a27` | `sales.menu_id` 추가 (FK → menus), `sales.product_id` NULL 허용 (#29)                                                                                                         |
| 12   | `c7a3e9f2b15d` | `sales_uploads` 테이블 추가 (판매 CSV 업로드 이력, FK → stores) (#54)                                                                                                         |
| 13   | `d2f8a6c4e913` | `products.is_active` 추가 (품목 논리 삭제, 기존 품목은 true) (#41)                                                                                                            |
| 14   | `e5b9c1d7a204` | `products.order_cycle_days`·`supplier_id` FK, `order_draft_items` 근거 4개 + `explanation`(jsonb, `predict_reason` 대체), `orders.draft_id` unique 제거 (#65) |
| 15   | `f3a8d2c6b571` | `order_draft_item_logs.item_id` NULL 허용 + FK ON DELETE SET NULL (초안 재생성 때 수정 이력 보존, PR #76)                                                     |
| 16   | `a1c4e7b9d382` | `orders.supplier_id`(FK → suppliers, ON DELETE SET NULL)·`supplier_name` 추가, 기존 발주 채우기 (#80)                                                          |
| 17   | `b7d2f4a9c613` | `order_draft_items.adjusted_base_quantity`·`previous_adjusted_quantity`, `order_draft_item_logs.change_type` 추가 (재생성 시 오래된 수정값 초기화) (#78) |
| 18   | `c3e8a1f5d927` | `order_drafts` 매장당 PENDING 1개 부분 유니크 인덱스, 기존 중복 PENDING은 최신 1개만 남기고 `EXPIRED` (#79) |
| 19   | `d4f9b2c6e815` | `order_items.lead_time` 추가 (발주 시점 리드타임, 기존 발주는 NULL) (#121) |
| 20   | `e6a1c3f8b247` | `store_events` 테이블 추가 (매장 일정: 단체 주문·행사·휴무) (#141) |
| 21   | `620d3987a4cf` | `menu_aliases` 테이블 추가 (POS 메뉴 이름 별칭) (#174, PR #178) — **현재 head** |

## 규칙과 다른 점 (리팩터 예정)

| 항목           | 팀 규칙                        | 현재 코드                            | 대상                                                                              |
| -------------- | ------------------------------ | ------------------------------------ | --------------------------------------------------------------------------------- |
| 삭제 방식      | `is_active=false` (논리 삭제)  | 물리 삭제 (삭제 API 없음)            | stores (products는 #41에서 논리 삭제로 변경)                                      |
| enum           | `Enum(..., native_enum=False)` | native enum `userrole`               | users.role                                                                        |
| 상태값         | —                              | enum 없이 `varchar`                  | order_drafts.status, orders.status, inventory_logs.change_type, alerts.alert_type |
| 재고 중복 방지 | —                              | `(store_id, product_id)` unique 없음 | inventory                                                                         |