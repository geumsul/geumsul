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

/* ---------- 품목 ---------- */

export type Item = {
  id: number;
  name: string;
  category: string;
  unit: string;
  bundle: string; // TODO: 묶음 단위 숫자(pack_size)로 받아야 함
  safetyStock: number;
  leadTimeDays: number;
  supplier: string;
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
  updatedAt: string; // ISO 시각
  isLow?: boolean; // 서버가 주는 재고 부족 여부 (is_low_stock). 없으면 화면에서 stock < safetyStock으로 계산
};

export type InventoryChangeMode = 'adjust' | 'dispose';

export type InventoryChange = {
  itemId: number;
  currentStock: number; // 서버는 증감량(amount)을 받아서, 실사 수량 - 현재고로 계산할 때 씀
  mode: InventoryChangeMode;
  quantity: number;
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
  category: string; // 서버에 아직 없음 (#57). 없으면 ''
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
};

/* ---------- 발주 초안 ---------- */

// expired(만료)는 백엔드에 있어도 MVP 화면에선 안 보여줌
export type DraftStatus = 'pending' | 'approved' | 'rejected' | 'expired';

export type DraftSummary = {
  id: number;
  targetDate: string | null; // 입고 예정일 (YYYY-MM-DD). 서버엔 아직 없음 → 생성일로 보여줌
  createdAt: string;
  itemCount: number;
  amount: number | null; // 서버에 단가 없어서 아직 계산 못 함 (#54) → "-"
  status: DraftStatus;
};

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
  demand: number | null; // 예측 수요. 서버에 아직 없음
  recommended: number;
  final: number; // 사장님이 고친 최종 수량
  unit: string;
  supplier: string;
  price: number | null; // 단가. 서버에 아직 없음 (#54)
  factors: DraftFactor[]; // TODO: AI 쪽 JSON 구조 나오면 맞추기
  reason?: string; // 서버 predict_reason (AI 예측 근거 글)
};

export type DraftDetail = DraftSummary & { items: DraftItem[] };

/* ---------- 발주 · 입고 ---------- */

// MVP는 부분 입고 없이 발주됨 → 입고 완료 두 단계만 씀
export type OrderStatus = 'ordered' | 'received';

export type OrderSummary = {
  id: number;
  orderedAt: string;
  supplier: string; // 서버에 아직 없음 → ''
  itemCount: number | null;
  amount: number | null; // 서버에 아직 없음 (#54) → "-"
  status: OrderStatus;
  expectedDate: string | null; // YYYY-MM-DD. 서버에 아직 없음
};

export type OrderItem = {
  id: number;
  name: string;
  detail: string;
  ordered: number;
  received: number;
  unit: string;
  price: number | null;
};

export type OrderDetail = OrderSummary & { items: OrderItem[] };

/* ---------- 대시보드 ---------- */

export type DashboardSummary = {
  pendingDraftsCount: number; // 확인할(대기) 초안 개수
  todayDraft: { id: number; itemCount: number; amount: number | null; status: DraftStatus } | null; // 서버엔 없음 (mock만)
  lowStockCount: number;
  shortages: { itemId: number; name: string; detail: string; stock: number; safetyStock: number; unit: string }[];
  weeklyOrderAmount: number;
  weeklyOrderChangeRate: number | null; // 지난주 대비 %. 서버엔 없음
  todaySalesRevenue: number | null; // 오늘 판매 금액
  weeklySales: { date: string; amount: number }[]; // 서버엔 없음 → 빈 배열
  unreadAlertsCount: number;
};
