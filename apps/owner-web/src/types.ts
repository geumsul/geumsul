/**
 * 화면이랑 API가 같이 쓰는 데이터 타입
 * 필드 이름은 camelCase로 씀. 백엔드는 snake_case로 줄 거라 api/client.ts에서 자동으로 바꿔줌
 * TODO: 백엔드 API 명세 나오면 필드 이름 맞추기
 */

/* ---------- 계정 · 매장 ---------- */

export type User = {
  id: number;
  name: string;
  email: string;
};

export type Store = {
  id: number;
  name: string;
  businessType: string; // MVP는 카페만 지원해서 항상 'cafe'
  address: string;
};

/** 매장 등록·수정 때 보내는 값. 업종은 api에서 'cafe'로 고정해서 붙임 */
export type StoreInput = { name: string; address: string };

/* ---------- 거래처 ---------- */

export type Supplier = {
  id: number;
  name: string;
  contactInfo: string | null; // 연락처
  orderDeadline: string | null; // 주문 마감 시각 "HH:MM" (24시간)
  minOrderQuantity: number; // 최소 주문 수량 (1 이상)
};

export type SupplierInput = Omit<Supplier, 'id'>;

/* ---------- 품목 ---------- */

export type Item = {
  id: number;
  name: string;
  category: string; // 화면 이름 (예: 원두). 없으면 ''
  unit: string; // 화면 이름 (예: g, 개)
  packSize: number | null; // 묶음 1개에 든 기본 단위 수량 (예: 우유 1팩 = 1000 ml). 없으면 기본 단위 1개로 계산
  unitPrice: number | null; // 묶음 1개 가격 (원). 발주 금액 계산에 씀
  safetyStock: number;
  leadTimeDays: number;
  supplierId: number | null; // 거래처 id. null이면 거래처 미지정 (거래처를 지우면 그 품목은 null이 됨)
  supplier: string; // 화면에 보여줄 거래처 이름. 미지정이면 ''
};

export type ItemInput = Omit<Item, 'id'>;

/* ---------- 재고 ---------- */

export type InventoryItem = {
  itemId: number;
  name: string;
  detail: string;
  stock: number;
  unit: string;
  safetyStock: number;
  updatedAt: string | null; // ISO 시각. 재고가 한 번도 바뀐 적 없으면 null
  isLow?: boolean; // 서버가 주는 재고 부족 여부 (is_low_stock). 없으면 화면에서 stock < safetyStock으로 계산
};

export type InventoryChangeMode = 'adjust' | 'dispose';

export type InventoryChange = {
  itemId: number;
  mode: InventoryChangeMode;
  quantity: number; // 실사: 실제로 센 수량 / 폐기: 폐기할 수량
  memo: string;
};

/* ---------- 메뉴 · 레시피 ---------- */

/** 메뉴 한 잔(한 개) 만들 때 드는 재료 */
export type RecipeLine = {
  id?: number; // 레시피 줄 id (백엔드 menu_recipes.id). 수정·삭제할 때 씀
  itemId: number; // 재료 id (백엔드 product_id)
  itemName: string;
  unit: string;
  quantity: number;
};

export type Menu = {
  id: number;
  name: string;
  category: string; // 분류 (커피/논커피/디저트). 없으면 ''
  price: number | null; // 서버는 가격 비워둘 수 있음. null이면 화면에 "-"
  recipe: RecipeLine[];
};

export type MenuInput = {
  name: string;
  category: string;
  price: number | null;
  recipe: { itemId: number; quantity: number }[];
};

/* ---------- 판매 업로드 ---------- */

export type SalesUploadFailure = {
  row: number;
  content: string;
  reason: string;
  hint: string;
};

export type SalesUploadResult = {
  id: number;
  fileName: string;
  uploadedAt: string;
  total: number;
  success: number;
  failed: number;
  failures: SalesUploadFailure[];
  /** 한 줄이라도 틀려서 파일 전체가 저장 안 됨 (서버 CSV 업로드는 전부 성공 아니면 전부 실패) */
  rejected?: boolean;
  /** 못 찾은 메뉴 이름 (#174). 이력 목록에는 없음 → [] */
  unmatched: UnmatchedMenu[];
  /** 재고 기록이 판매량보다 적었던 재료 (#185). 판매는 저장됐고 그 재료 재고는 0으로 맞춤. 이력 목록에는 없음 → [] */
  warnings: StockShortageWarning[];
};

/** 판매 차감 때 기록상 재고가 모자랐던 재료 (#185, 서버 warnings) */
export type StockShortageWarning = {
  productId: number;
  productName: string;
  unit: string; // 화면 단위 (g, ml, 개 ...)
  recordedStock: number; // 차감 전 기록상 재고
  required: number; // 이번 판매로 필요한 양
  shortage: number; // 모자란 양
};

/** 업로드에서 못 찾은 POS 메뉴 이름 (#174) */
export type UnmatchedMenu = {
  name: string;
  rows: number[]; // 그 이름이 나온 줄 번호
  quantity: number; // 판매수량 합
};

/** POS 메뉴 이름 → 내 메뉴 연결 (#174). 업로드 때 메뉴명이 정확히 같지 않으면 이 별칭으로 찾음 */
export type MenuAlias = {
  id: number;
  alias: string;
  menuId: number;
  menuName: string;
  createdAt: string;
};

/** 미매칭 이름 추천 (#174). method: ai = Gemini, similarity = 글자 유사도. 저장은 사장님이 확인해야 함 */
export type MenuSuggestion = {
  name: string;
  menuId: number | null;
  menuName: string | null;
  reason: string;
  method: 'ai' | 'similarity';
};

/** 업로드에 쓸 열 이름 (#173). 비어 있으면 서버가 기존 열 이름으로 자동으로 찾음 */
export type SalesUploadColumns = {
  dateColumn: string | null;
  menuColumn: string | null;
  quantityColumn: string | null;
};

/** POST /sales/upload/preview 응답 (#173). 저장하지 않음 */
export type SalesUploadPreview = {
  fileName: string;
  sheetName: string | null; // xlsx 첫 시트 이름, CSV는 null
  columns: string[]; // 첫 줄(헤더) 그대로
  rows: string[][]; // 앞 5줄 (전부 문자열)
  totalRows: number; // 빈 줄 뺀 데이터 줄 수
  suggested: SalesUploadColumns; // 자동으로 찾은 열 (열 고르기 기본값)
};

/* ---------- 발주 초안 ---------- */

// expired(만료): 오늘 초안을 만들 때 이전 날짜의 대기 초안이 만료됨 (서버 EXPIRED, #79/#130). 목록에 '만료'로 보여주고 승인·반려·수정 불가
export type DraftStatus = 'pending' | 'approved' | 'rejected' | 'expired';

export type DraftSummary = {
  id: number;
  targetDate: string | null; // 입고 예정일 (YYYY-MM-DD). 서버엔 아직 없음 → 생성일로 보여줌
  createdAt: string;
  itemCount: number;
  amount: number | null; // 합계 금액. 단가 있는 품목이 하나도 없으면 null → "-"
  status: DraftStatus;
  resetCount?: number; // 추천이 바뀌어 수정값이 초기화된 품목 수 (목록 응답에 품목이 있을 때만 계산)
  /** 초안 만들 때 쓴 예측 모델 (#119/#122). null = 여러 모델 섞임·예전 초안·더미 초안 → 화면에 "-" */
  model?: DraftModel | null;
};

/** 일정이 초안 품목에 준 영향 (#141 explanation.factors 의 event:* 요인) */
export type DraftEventFactor = {
  type: StoreEventType;
  label: string; // 서버 문구 그대로 (예: "12/10 단체 주문 40개 (커피) 중 +40개 반영")
  effect: number; // 늘거나(+) 준(−) 재료량 (품목 단위)
  menuQty: number | null; // 늘거나 준 메뉴 개수
  eventDate: string | null;
  category: string | null; // 휴무는 null
};

/** 추천 근거: 예측 재료량(menu:* effect 합) + 일정 요인 */
export type DraftBasis = { forecast: number | null; events: DraftEventFactor[] };

/**
 * 콜드스타트 기준 (#171, 서버 explanation.cold_start_basis): 판매 기록이 14일 미만인 메뉴를 무엇으로 계산했는지
 * - OWN_AVERAGE: 이 메뉴의 최근 판매 평균 / CATEGORY_AVERAGE: 판매가 없는 신메뉴라 같은 분류 다른 메뉴들의 평균
 */
export type ColdStartMethod = 'OWN_AVERAGE' | 'CATEGORY_AVERAGE';
export type ColdStartBasis = {
  menuId: number;
  menuName: string;
  method: ColdStartMethod;
  category: string | null;
  historyDays: number; // 이 메뉴 판매 기록 날짜 수
  periodFrom: string; // 평균 기간 (YYYY-MM-DD)
  periodTo: string;
  salesDays: number; // 나눈 판매일 수
  menuCount: number; // 평균에 쓴 메뉴 수 (자기 평균은 1)
  dailyQty: number; // 메뉴 하루 수요
};

/** 발주 초안 예측 모델 (서버 model_name / model_version / algorithm) */
export type DraftModel = { name: string; version: string | null; algorithm: string | null };

export type DraftFactor = {
  label: string;
  value: number; // 영향 % (마이너스 가능)
  detail: string;
};

export type DraftItem = {
  id: number;
  name: string;
  detail: string;
  stock: number | null; // 현재고 (재고 목록에서 붙임)
  demand: number | null; // 예측 수요 (서버 forecast_qty, #65). 수동·예전 초안은 null
  recommended: number;
  final: number; // 사장님이 고친 최종 수량
  unit: string;
  productId: number; // 품목 id (발주 초안에서 거래처 바로 지정할 때 씀)
  supplier: string; // 거래처 이름. 미지정이면 ''
  price: number | null; // 단가 (묶음 1개 가격). 없으면 null
  packSize?: number | null; // 묶음 1개에 든 기본 단위 수량. 없으면 price를 기본 단위 1개 가격으로 봄 (서버와 같은 계산)
  factors: DraftFactor[]; // TODO: AI 쪽 JSON 구조 나오면 맞추기
  reason?: string; // AI 예측 근거 글 (서버 explanation.factors 의 label 을 이어 붙임, #65)
  /**
   * 초안 다시 만들 때 추천값이 바뀌어서 사장님이 고친 수량을 초기화했는지 (#78 서버 adjustment_reset, #85)
   * true면 final은 새 추천값이고, previousAdjusted에 예전에 고쳤던 수량이 있음
   * 추천값이 그대로면 서버가 고친 수량을 유지해서 false
   */
  adjustmentReset?: boolean;
  previousAdjusted?: number | null; // 서버 previous_adjusted_quantity
  /**
   * 추천 수량 근거 (#142): 원래 AI 예측 재료량 + 매장 일정(단체 주문·행사·휴무)으로 늘거나 준 재료량
   * 서버 explanation.factors 의 menu:* (예측) 과 event:* (일정, #141) 를 나눠 담음. 둘 다 없으면 undefined
   */
  basis?: DraftBasis;
  coldStart?: ColdStartBasis[]; // 콜드스타트 기준 (#171). 없으면 undefined
};

export type DraftDetail = DraftSummary & { items: DraftItem[] };

/** AI 초안 새로 만들기 결과 (POST /order-drafts/generate, #93) */
export type DraftGenerateResult = {
  message: string; // 서버 안내 문구 (그대로 보여줌)
  created: boolean; // true = 새 초안 / false = 오늘 대기 중인 초안을 갱신했거나 만들 게 없음
  draftId: number | null; // 만들어지거나 갱신된 초안. 부족한 재료가 없고 오늘 초안도 없으면 null
  skippedMenus: string[]; // 예측이 없어 계산에서 빠진 메뉴 이름
  resetCount: number; // 추천이 바뀌어 사장님 수정값을 초기화한 품목 수 (#78)
  warnings: DraftGenerateWarning[]; // 휴무일에 단체 주문·행사가 같이 있을 때 등 (#141). 없으면 []
};

/** 초안 생성 경고 (#141). message는 그대로 보여주고 eventIds로 일정 화면 연결 */
export type DraftGenerateWarning = { code: string; eventDate: string | null; eventIds: number[]; message: string };

/* ---------- 매장 일정 (#141/#142) ---------- */

/** 단체 주문 / 행사 / 휴무 (서버 값 그대로) */
export type StoreEventType = 'GROUP_ORDER' | 'EVENT' | 'CLOSED';

/** 매장 일정. 유형에 따라 쓰는 칸이 다름: 단체 주문 = 분류+수량, 행사 = 분류+배율, 휴무 = 날짜만 */
export type StoreEvent = {
  id: number;
  eventDate: string; // YYYY-MM-DD
  eventType: StoreEventType;
  category: string | null; // 메뉴 분류 (menus.category). 휴무는 null
  quantity: number | null; // 단체 주문 메뉴 개수
  multiplier: number | null; // 행사 배율 (1.5 = 평소의 1.5배)
  memo: string | null;
  createdAt: string;
};

/** 일정 등록 입력. 유형에 안 쓰는 칸은 안 보냄 (휴무에 category 등 보내면 서버 422) */
export type StoreEventInput = {
  eventDate: string;
  eventType: StoreEventType;
  category?: string;
  quantity?: number;
  multiplier?: number;
  memo?: string;
};

/* ---------- 발주 · 입고 ---------- */

// MVP는 부분 입고 없이 발주됨 → 입고 완료 두 단계만 씀
export type OrderStatus = 'ordered' | 'received';

export type OrderSummary = {
  id: number;
  orderedAt: string;
  supplier: string; // 품목 거래처. 여러 곳이면 "A 외 n곳", 없으면 ''
  itemCount: number | null;
  amount: number | null; // 합계 금액. 단가 없으면 null → "-"
  status: OrderStatus;
  /**
   * 입고 예정일 (YYYY-MM-DD). 서버 expected_arrival_date (#95, BE 계산)
   * = 발주일 + 품목 리드타임, 품목이 여러 개면 가장 늦은 품목 기준. null이면 화면에 "-"
   */
  expectedDate: string | null;
};

export type OrderItem = {
  id: number;
  name: string;
  detail: string;
  ordered: number;
  received: number;
  unit: string;
  price: number | null;
  expectedDate?: string | null; // 품목별 입고 예정일 (서버 items[].expected_arrival_date, #95)
};

export type OrderDetail = OrderSummary & { items: OrderItem[] };

/** 발주 조회 기간 (#124). YYYY-MM-DD, 한국 시간 발주일 기준, 양 끝 포함. null = 그쪽 제한 없음 */
export type OrderPeriod = { from: string | null; to: string | null };

/** 이번 달 발주 집계 (GET /orders/summary, #120) */
export type OrderMonthSummary = {
  month: string; // 'YYYY-MM'
  startDate: string; // 그 달 1일
  endDate: string; // 그 달 마지막 날
  orderCount: number;
  totalAmount: number | null; // 단가 있는 품목이 하나도 없으면 null → "-"
  pendingCount: number; // 그 달 발주 중 아직 입고 안 된 건수
};

/* ---------- 대시보드 ---------- */

export type DashboardSummary = {
  pendingDraftsCount: number; // 확인할(대기) 초안 개수
  todayDraft: { id: number; itemCount: number; amount: number | null; status: DraftStatus } | null; // 오늘 만든 초안. 없으면 null
  lowStockCount: number;
  shortages: { itemId: number; name: string; detail: string; stock: number; safetyStock: number; unit: string }[];
  weeklyOrderAmount: number | null; // 단가 있는 품목이 없어서 계산 못 하면 null → "-"
  weeklyOrderChangeRate: number | null; // 지난주 대비 %. 비교 못 하면 null
  todaySalesRevenue: number | null; // 오늘 판매 금액
  weeklySales: { date: string; amount: number }[]; // 최근 7일 일별 매출
  unreadAlertsCount: number;
};

/* ---------- 예측 성능 (#108) ---------- */

/** 백테스트 한 날. ds = 날짜 (YYYY-MM-DD) */
export type BacktestPoint = { ds: string; actual: number; pred: number };

/** 모델 성능 지표. 서버에서 키가 전부 선택이라 없을 수 있음 → 화면에서 "-" */
export type ModelMetrics = {
  dataset?: string | null; // 'maven' 등
  wape?: number | null; // 주 지표. 0.149 = 평균 14.9% 빗나감
  mae?: number | null;
  rmse?: number | null;
  trainPeriod?: { from?: string | null; to?: string | null } | null;
  testPeriod?: { from?: string | null; to?: string | null } | null;
  backtestSample?: BacktestPoint[] | null; // 최대 60개
  folds?: { fold: number; trainWape?: number | null; testWape?: number | null; trainMae?: number | null; testMae?: number | null }[] | null;
};

/** GET /model-versions 한 줄 (최신순 배열) */
export type ModelVersion = {
  id: number;
  name: string; // menu_demand_naive_lag7 = 기준선(지난주 같은 요일), menu_demand = Prophet(이전 모델), menu_demand_lgbm_global = LightGBM
  version: string;
  algorithm: string;
  metrics: ModelMetrics | null;
  isActive: boolean;
  trainedAt: string | null;
  createdAt: string;
};
