/**
 * 화면에서 쓰는 API 함수 모음
 * - 화면은 여기 있는 함수만 부름 (fetch 직접 쓰거나 mocks import 하면 안 됨)
 * - USE_MOCK이면 mocks/ 데이터, 아니면 실제 백엔드로 요청
 * - 서버 응답 모양이 화면 타입이랑 다른 건 여기 toXxx() 함수에서 맞춤 (#53)
 *   서버에 아직 없는 값은 null 또는 ''로 두고 화면에서 "-"로 보여줌
 * 서버 경로: server/app/api/v1/ (client.ts가 /api/v1 붙임)
 */
import type {
  DashboardSummary, DraftDetail, DraftItem, DraftStatus, DraftSummary, InventoryChange, InventoryItem, Item, ItemInput,
  Menu, MenuInput, OrderDetail, OrderStatus, OrderSummary, SalesUploadResult, Store, StoreInput, User,
} from '../types';
import { BUSINESS_TYPE } from '../constants';
import { ApiError, USE_MOCK, mockList, mockResponse, mockScenario, request, tokenStorage } from './client';
import { accountMock } from '../mocks/account';
import { itemsMock } from '../mocks/items';
import { menusMock } from '../mocks/menus';
import { inventoryMock } from '../mocks/inventory';
import { salesMock, SALES_CSV_TEMPLATE } from '../mocks/sales';
import { draftsMock } from '../mocks/drafts';
import { ordersMock } from '../mocks/orders';
import { dashboardMock } from '../mocks/dashboard';

export { ApiError, USE_MOCK, tokenStorage, mockScenario };
export type { MockScenario } from './client';

/**
 * 서버에 아직 없는 기능. false면 화면에서 그 부분 숨김
 * 백엔드 이슈 끝나면 여기서 true로 바꾸고 API 맞추면 됨
 */
export const FEATURES = {
  itemCategoryBundle: USE_MOCK, // 품목 카테고리·묶음 단위 (#30)
  menuCategory: USE_MOCK, // 메뉴 분류 (#57)
  salesHistory: USE_MOCK, // 판매 업로드 이력 (#54)
};

/** 서버 상태값은 대문자 (PENDING 등) → 화면은 소문자 */
const lower = <T extends string>(value: string) => value.toLowerCase() as T;

/* ---------- 로그인 · 회원가입 ---------- */

type TokenResponse = { accessToken: string };

export const authApi = {
  /** 서버 로그인은 form 방식. 이메일을 username 칸에 넣어서 보냄 */
  async login(email: string, password: string) {
    let result: TokenResponse;
    if (USE_MOCK) {
      result = await mockResponse(() => accountMock.login(), 'session');
    } else {
      const form = new FormData();
      form.append('username', email);
      form.append('password', password);
      result = await request<TokenResponse>('/auth/login', { method: 'POST', body: form });
    }
    tokenStorage.set(result.accessToken);
  },
  /** 서버 가입 응답엔 토큰이 없어서 가입하고 바로 로그인함 */
  async signup(input: { name: string; email: string; password: string }) {
    if (USE_MOCK) {
      tokenStorage.set((await mockResponse(() => accountMock.signup(input), 'session')).accessToken);
      return;
    }
    await request('/auth/signup', { method: 'POST', body: input });
    await authApi.login(input.email, input.password);
  },
  me: (): Promise<User> => (USE_MOCK ? mockResponse(() => accountMock.me(), 'session') : request('/users/me')),
  /** 로그인 상태 확인용: 내 정보 + 내 매장 (매장 없으면 null) */
  async session(): Promise<{ user: User; store: Store | null }> {
    if (USE_MOCK) return mockResponse(() => ({ user: accountMock.me(), store: accountMock.getStore() }), 'session');
    const [user, store] = await Promise.all([authApi.me(), storesApi.getMine()]);
    return { user, store };
  },
  logout() {
    tokenStorage.clear(); // TODO: 백엔드 logout API 생기면 같이 부르기
  },
  hasToken: () => tokenStorage.get() !== null,
};

/* ---------- 매장 ---------- */

export const storesApi = {
  /** 내 매장. 아직 없으면 null (서버는 404 줌) */
  async getMine(): Promise<Store | null> {
    // 빈 데이터 모드면 매장 없음으로 보여줌. 단 방금 등록한 매장은 보여줌
    if (USE_MOCK) return mockResponse(() => (mockScenario() === 'empty' && !accountMock.registeredNow() ? null : accountMock.getStore()));
    try {
      return await request<Store>('/stores/me');
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  },
  // 업종은 화면에서 안 고르고 여기서 cafe로 고정해서 보냄 (business_type: "cafe")
  create: (input: StoreInput): Promise<Store> => {
    const body = { ...input, businessType: BUSINESS_TYPE };
    return USE_MOCK ? mockResponse(() => accountMock.createStore(body)) : request('/stores/', { method: 'POST', body });
  },
  update: (input: StoreInput): Promise<Store> => {
    const body = { ...input, businessType: BUSINESS_TYPE };
    return USE_MOCK ? mockResponse(() => accountMock.updateStore(body)) : request('/stores/me', { method: 'PUT', body });
  },
};

/* ---------- 거래처 · 품목 (서버 products) ---------- */

type SupplierResponse = { id: number; name: string };
type ProductResponse = {
  id: number;
  name: string;
  unit: string;
  safetyStock: number | null;
  leadTime: number | null;
  expirationDate?: string | null;
  supplierId: number | null;
};

const fetchSuppliers = () => request<SupplierResponse[]>('/suppliers/');
const fetchProducts = () => request<ProductResponse[]>('/products/');

/** 품목·재고·초안·발주에서 이름 붙일 때 씀: id → 품목, id → 거래처 이름 */
async function fetchLookups() {
  const [products, suppliers] = await Promise.all([fetchProducts(), fetchSuppliers()]);
  const productOf = new Map(products.map((product) => [product.id, product]));
  const supplierName = new Map(suppliers.map((supplier) => [supplier.id, supplier.name]));
  const supplierOf = (product?: ProductResponse) => (product?.supplierId != null ? supplierName.get(product.supplierId) ?? '' : '');
  return { products, suppliers, productOf, supplierOf };
}

const toItem = (product: ProductResponse, supplier: string): Item => ({
  id: product.id,
  name: product.name,
  category: '', // #30 전까지 없음
  unit: product.unit,
  bundle: '', // #30 전까지 없음
  safetyStock: product.safetyStock ?? 0,
  leadTimeDays: product.leadTime ?? 0,
  supplier,
});

export type ItemOptions = { categories: string[]; units: string[]; suppliers: string[] };

export const itemsApi = {
  async list(): Promise<Item[]> {
    if (USE_MOCK) return mockResponse(() => mockList(itemsMock.list()));
    const { products, productOf, supplierOf } = await fetchLookups();
    return products.map((product) => toItem(product, supplierOf(productOf.get(product.id))));
  },
  /** 화면은 거래처 이름으로 고름 → 서버엔 supplier_id로 보냄 */
  async create(input: ItemInput): Promise<Item> {
    if (USE_MOCK) return mockResponse(() => itemsMock.create(input));
    const suppliers = await fetchSuppliers();
    const supplierId = suppliers.find((supplier) => supplier.name === input.supplier)?.id ?? null;
    const created = await request<ProductResponse>('/products/', {
      method: 'POST',
      body: { name: input.name, unit: input.unit, safetyStock: input.safetyStock, leadTime: input.leadTimeDays, supplierId },
    });
    return toItem(created, input.supplier);
  },
  /** 품목 추가 폼에서 고르는 값들. 카테고리·단위는 고정값, 거래처는 서버 목록 */
  async options(): Promise<ItemOptions> {
    if (USE_MOCK) return mockResponse(() => itemsMock.options());
    const suppliers = await fetchSuppliers();
    return { ...itemsMock.options(), suppliers: suppliers.map((supplier) => supplier.name) };
  },
};

/* ---------- 메뉴 · 레시피 ---------- */
/*
 * 서버 기준 (#55, #56)
 *   GET    /menus/        메뉴 목록 (recipe 포함)
 *   POST   /menus/        메뉴 추가 { name, price, recipe: [{ product_id, quantity }] }
 *   PUT    /menus/{id}    메뉴 수정. recipe는 통째로 바꿈 (보낸 목록이 새 레시피)
 *   DELETE /menus/{id}    판매 중지 (목록에서 빠짐)
 * 레시피 줄 단위 API는 없음. 분류(category)는 서버에 아직 없음 (#57)
 * 같은 이름 메뉴 있으면 409 → 서버 메시지 그대로 보여줌
 */

type MenuResponse = {
  id: number;
  name: string;
  category?: string | null;
  price?: number | null;
  recipe?: { id?: number; productId: number; productName?: string; unit?: string; quantity: number }[];
};

/** 레시피에 재료 이름·단위가 안 오면 품목 목록에서 채움 */
const toMenu = (menu: MenuResponse, productOf: Map<number, ProductResponse>): Menu => ({
  id: menu.id,
  name: menu.name,
  category: menu.category ?? '',
  price: menu.price ?? null,
  recipe: (menu.recipe ?? []).map((line) => {
    const product = productOf.get(line.productId);
    return { id: line.id, itemId: line.productId, itemName: line.productName ?? product?.name ?? '(삭제된 재료)', unit: line.unit ?? product?.unit ?? '', quantity: Number(line.quantity) };
  }),
});

const toMenuBody = (input: MenuInput) => ({
  name: input.name,
  price: input.price,
  ...(FEATURES.menuCategory ? { category: input.category } : {}),
  recipe: input.recipe.map((line) => ({ productId: line.itemId, quantity: line.quantity })),
});

async function productMap() {
  return new Map((await fetchProducts()).map((product) => [product.id, product]));
}

export const menusApi = {
  async list(): Promise<Menu[]> {
    if (USE_MOCK) return mockResponse(() => mockList(menusMock.list()));
    const [menus, products] = await Promise.all([request<MenuResponse[]>('/menus/'), productMap()]);
    return menus.map((menu) => toMenu(menu, products));
  },
  async create(input: MenuInput): Promise<Menu> {
    if (USE_MOCK) return mockResponse(() => menusMock.create(input));
    const [created, products] = await Promise.all([request<MenuResponse>('/menus/', { method: 'POST', body: toMenuBody(input) }), productMap()]);
    return toMenu(created, products);
  },
  /** 메뉴 수정. 레시피 전체를 같이 보냄 */
  async update(menu: Menu, input: MenuInput): Promise<Menu> {
    if (USE_MOCK) return mockResponse(() => menusMock.update(menu.id, input));
    const [updated, products] = await Promise.all([request<MenuResponse>(`/menus/${menu.id}`, { method: 'PUT', body: toMenuBody(input) }), productMap()]);
    return toMenu(updated, products);
  },
  /** 메뉴 삭제 (서버에선 판매 중지 처리) */
  remove: async (id: number): Promise<void> => {
    if (USE_MOCK) return mockResponse(() => menusMock.remove(id));
    await request(`/menus/${id}`, { method: 'DELETE' });
  },
};

/* ---------- 재고 ---------- */

type InventoryResponse = {
  productId: number;
  productName: string;
  quantity: number;
  lastUpdated: string;
  isLowStock?: boolean;
  unit?: string;
  safetyStock?: number;
};

export const inventoryApi = {
  /** 재고 목록. 단위·안전재고는 품목 목록에서 붙임 */
  async list(): Promise<InventoryItem[]> {
    if (USE_MOCK) return mockResponse(() => mockList(inventoryMock.list()));
    const [inventory, products] = await Promise.all([request<InventoryResponse[]>('/inventory/'), productMap()]);
    return inventory.map((row) => {
      const product = products.get(row.productId);
      return {
        itemId: row.productId,
        name: row.productName ?? product?.name ?? '',
        detail: '',
        stock: Number(row.quantity),
        unit: row.unit ?? product?.unit ?? '',
        safetyStock: Number(row.safetyStock ?? product?.safetyStock ?? 0),
        updatedAt: row.lastUpdated,
        isLow: row.isLowStock,
      };
    });
  },
  /**
   * 실사 조정·폐기. 서버는 둘 다 /inventory/adjust 하나로 받고 amount는 증감량(+/-)
   *   실사 조정: amount = 실제 수량 - 현재고, change_type ADJUST
   *   폐기:     amount = -폐기 수량,        change_type DISCARD
   * TODO: #31에서 실제 수량 입력 방식으로 바뀌면 다시 맞추기
   */
  async change(input: InventoryChange): Promise<InventoryItem> {
    if (USE_MOCK) return mockResponse(() => inventoryMock.change(input));
    const dispose = input.mode === 'dispose';
    const amount = dispose ? -input.quantity : input.quantity - input.currentStock;
    if (amount !== 0) {
      await request('/inventory/adjust', {
        method: 'POST',
        body: { productId: input.itemId, amount, changeType: dispose ? 'DISCARD' : 'ADJUST', notes: input.memo },
      });
    }
    // 서버 응답은 수량만 줘서 목록 다시 받아서 그 품목 찾음
    const updated = (await inventoryApi.list()).find((item) => item.itemId === input.itemId);
    if (!updated) throw new ApiError(404, '품목을 찾을 수 없어요.');
    return updated;
  },
};

/* ---------- 판매 업로드 ---------- */

type SalesUploadResponse = {
  message?: string;
  totalRows: number;
  created: number;
  updated: number;
  failed: number;
  errors?: { row: number; reason: string }[];
};

type RowError = { row: number; reason: string };

/**
 * 서버 CSV 에러에서 틀린 행 목록 꺼냄. 모양이 아직 확정 안 돼서 아래를 다 받음
 *   { errors: [{ row, reason | message | error }] }, [{ row, reason }], { detail: ... }
 *   "3행: 메뉴 없음" 같은 글 (줄마다 행 번호가 있으면 행으로 나눔)
 * 행 번호 없는 에러(파일 형식 등)는 빈 배열 → 메시지만 보여줌
 */
function toRowErrors(source: unknown): RowError[] {
  if (source == null) return [];
  if (typeof source === 'string') {
    return source.split(/\r?\n|;\s*/).flatMap((line) => {
      // "3행: ...", "3번째 줄 ...", "row 3: ..." 모양
      const match = line.match(/(\d+)\s*(?:행|번째\s*줄)\s*[:：-]?\s*(.*)/) ?? line.match(/row\s*(\d+)\s*[:：-]?\s*(.*)/i);
      return match ? [{ row: Number(match[1]), reason: match[2].trim() || line.trim() }] : [];
    });
  }
  if (Array.isArray(source)) {
    return source.flatMap((entry) => {
      if (!entry || typeof entry !== 'object') return typeof entry === 'string' ? toRowErrors(entry) : [];
      const value = entry as Record<string, unknown>;
      const row = Number(value.row ?? value.rowNumber ?? value.line ?? value.lineNumber);
      const reason = value.reason ?? value.message ?? value.error ?? value.msg ?? value.detail;
      return Number.isFinite(row) && row > 0 ? [{ row, reason: typeof reason === 'string' ? reason : JSON.stringify(reason ?? '') }] : [];
    });
  }
  if (typeof source === 'object') {
    const value = source as Record<string, unknown>;
    for (const key of ['errors', 'failures', 'rows', 'detail']) {
      const found = toRowErrors(value[key]);
      if (found.length) return found;
    }
    return toRowErrors(value.message);
  }
  return [];
}

/** 에러 행에 파일 원래 내용 붙임 (서버 행 번호는 제목 줄이 1행이라고 봄) */
async function withContent(file: File, errors: RowError[]) {
  const lines = (await file.text()).replace(/^\uFEFF/, '').split(/\r?\n/);
  return errors.map((error) => ({ row: error.row, content: lines[error.row - 1]?.trim() ?? '', reason: error.reason, hint: '' }));
}

/** 파일에서 제목 줄 빼고 데이터 행 수 */
async function countRows(file: File) {
  return (await file.text()).replace(/^\uFEFF/, '').split(/\r?\n/).slice(1).filter((line) => line.trim()).length;
}

export const salesApi = {
  /** 업로드 이력. 서버 API 없어서 실제 모드에선 화면에서 숨김 (FEATURES.salesHistory) */
  history: (): Promise<SalesUploadResult[]> =>
    USE_MOCK ? mockResponse(() => mockList(salesMock.history())) : Promise.resolve([]),
  async upload(file: File): Promise<SalesUploadResult> {
    if (USE_MOCK) {
      const result = await salesMock.upload(file);
      return mockResponse(() => result);
    }
    const form = new FormData();
    form.append('file', file);
    const base = { id: Date.now(), fileName: file.name, uploadedAt: new Date().toISOString() };
    let result: SalesUploadResponse;
    try {
      result = await request<SalesUploadResponse>('/sales/upload', { method: 'POST', body: form });
    } catch (error) {
      // 한 줄이라도 틀리면 서버가 4xx로 전체 거절함 → 틀린 행 목록으로 바꿔서 화면에 보여줌
      const rows = error instanceof ApiError && error.status >= 400 && error.status < 500 ? toRowErrors(error.detail) : [];
      if (rows.length === 0) throw error; // 행 정보 없는 에러는 메시지만
      return { ...base, total: await countRows(file), success: 0, failed: rows.length, failures: await withContent(file, rows), rejected: true };
    }
    const failures = await withContent(file, (result.errors ?? []).map((error) => ({ row: error.row, reason: error.reason })));
    // 200인데 실패 행이 있으면(서버가 이 방식으로 줄 때) 그래도 전체 실패로 봄
    const rejected = result.failed > 0 || failures.length > 0;
    return {
      ...base,
      total: result.totalRows,
      success: rejected ? 0 : result.created + result.updated,
      failed: rejected ? Math.max(result.failed, failures.length) : 0,
      failures,
      rejected,
    };
  },
  /** 메뉴 판매 CSV 양식. TODO: #29에서 서버 CSV 형식 확정되면 맞추기 */
  template: () => SALES_CSV_TEMPLATE,
};

/* ---------- 발주 초안 ---------- */

type DraftItemResponse = { id: number; productId: number; suggestedQuantity: number; adjustedQuantity: number | null; predictReason?: string | null };
type DraftResponse = { id: number; status: string; createdAt: string; targetDate?: string | null; items?: DraftItemResponse[] };

const toDraftSummary = (draft: DraftResponse): DraftSummary => ({
  id: draft.id,
  targetDate: draft.targetDate ?? null,
  createdAt: draft.createdAt,
  itemCount: draft.items?.length ?? 0,
  amount: null, // 단가 없음 (#54)
  status: lower<DraftStatus>(draft.status),
});

/** 초안 상세: 품목 이름·단위·거래처는 품목 목록에서, 현재고는 재고 목록에서 붙임 */
async function fetchDraft(id: number): Promise<DraftDetail> {
  const [draft, lookups, inventory] = await Promise.all([
    request<DraftResponse>(`/order-drafts/${id}`),
    fetchLookups(),
    request<InventoryResponse[]>('/inventory/'),
  ]);
  const stockOf = new Map(inventory.map((row) => [row.productId, Number(row.quantity)]));
  const items: DraftItem[] = (draft.items ?? []).map((line) => {
    const product = lookups.productOf.get(line.productId);
    const recommended = Number(line.suggestedQuantity);
    return {
      id: line.id,
      name: product?.name ?? `품목 #${line.productId}`,
      detail: '',
      stock: stockOf.get(line.productId) ?? null,
      demand: null,
      recommended,
      final: line.adjustedQuantity != null ? Number(line.adjustedQuantity) : recommended,
      unit: product?.unit ?? '',
      supplier: lookups.supplierOf(product),
      price: null,
      factors: [],
      reason: line.predictReason ?? undefined,
    };
  });
  return { ...toDraftSummary(draft), items };
}

export const draftsApi = {
  list: async (): Promise<DraftSummary[]> =>
    USE_MOCK ? mockResponse(() => mockList(draftsMock.list())) : (await request<DraftResponse[]>('/order-drafts/')).map(toDraftSummary),
  get: (id: number): Promise<DraftDetail> =>
    USE_MOCK ? mockResponse(() => draftsMock.get(id)) : fetchDraft(id),
  /** 최종 수량 수정. 서버 응답은 품목 1개라 초안 다시 받아옴 */
  async updateItem(draftId: number, itemId: number, final: number): Promise<DraftDetail> {
    if (USE_MOCK) return mockResponse(() => draftsMock.updateItem(draftId, itemId, final));
    await request(`/order-drafts/${draftId}/items/${itemId}`, { method: 'PATCH', body: { adjustedQuantity: final } });
    return fetchDraft(draftId);
  },
  async decide(id: number, status: Extract<DraftStatus, 'approved' | 'rejected'>): Promise<DraftDetail> {
    if (USE_MOCK) return mockResponse(() => draftsMock.setStatus(id, status));
    await request(`/order-drafts/${id}/${status === 'approved' ? 'approve' : 'reject'}`, { method: 'POST' });
    return fetchDraft(id);
  },
};

/* ---------- 발주 · 입고 ---------- */

type OrderResponse = { id: number; status: string; createdAt: string; items?: { id: number; productId: number; quantity: number }[] };

/** 서버 DELIVERED → 입고 완료, 나머지(ORDERED 등)는 발주됨 */
const toOrderStatus = (status: string): OrderStatus => (status.toUpperCase() === 'DELIVERED' ? 'received' : 'ordered');

const toOrderSummary = (order: OrderResponse): OrderSummary => ({
  id: order.id,
  orderedAt: order.createdAt,
  supplier: '', // 서버에 아직 없음
  itemCount: order.items ? order.items.length : null,
  amount: null, // #54
  status: toOrderStatus(order.status),
  expectedDate: null,
});

async function fetchOrder(id: number): Promise<OrderDetail> {
  const [order, products] = await Promise.all([request<OrderResponse>(`/orders/${id}`), productMap()]);
  const summary = toOrderSummary(order);
  const items = (order.items ?? []).map((line) => {
    const product = products.get(line.productId);
    const ordered = Number(line.quantity);
    return { id: line.id, name: product?.name ?? `품목 #${line.productId}`, detail: '', ordered, received: summary.status === 'received' ? ordered : 0, unit: product?.unit ?? '', price: null };
  });
  return { ...summary, itemCount: items.length, items };
}

/** MVP는 부분 입고 안 보여줌. mock이 다른 값 줘도 '발주됨'으로 맞춤 */
const normalizeStatus = <T extends { status: string }>(order: T) =>
  ({ ...order, status: (order.status === 'received' ? 'received' : 'ordered') as OrderStatus });

export const ordersApi = {
  list: async (): Promise<OrderSummary[]> =>
    USE_MOCK ? (await mockResponse(() => mockList(ordersMock.list()))).map(normalizeStatus) : (await request<OrderResponse[]>('/orders/')).map(toOrderSummary),
  get: async (id: number): Promise<OrderDetail> =>
    USE_MOCK ? normalizeStatus(await mockResponse(() => ordersMock.get(id))) : fetchOrder(id),
  /** 전량 입고 (PM 결정: 부분 입고·메모 없음, body 없이 보냄) */
  async receive(id: number): Promise<OrderDetail> {
    if (USE_MOCK) return normalizeStatus(await mockResponse(() => ordersMock.receive(id)));
    await request(`/orders/${id}/receive`, { method: 'POST' });
    return fetchOrder(id);
  },
};

/* ---------- 대시보드 ---------- */

type DashboardResponse = {
  pendingDraftsCount?: number;
  pendingOrdersCount?: number;
  thisWeekOrderAmount?: number | null;
  lowStockCount?: number;
  lowStockItems?: { productId: number; productName?: string; name?: string; quantity?: number; currentQuantity?: number; safetyStock?: number; unit?: string }[];
  todaySalesRevenue?: number | null;
  unreadAlertsCount?: number;
};

export const dashboardApi = {
  async summary(): Promise<DashboardSummary> {
    if (USE_MOCK) return mockResponse(() => dashboardMock.summary(mockScenario() === 'empty'));
    const data = await request<DashboardResponse>('/dashboard/summary');
    const lowItems = data.lowStockItems ?? [];
    // 부족 품목에 단위가 안 오면 품목 목록에서 붙임
    const products = lowItems.some((item) => !item.unit) ? await productMap() : new Map<number, ProductResponse>();
    return {
      pendingDraftsCount: data.pendingDraftsCount ?? 0,
      todayDraft: null,
      lowStockCount: data.lowStockCount ?? lowItems.length,
      shortages: lowItems.map((item) => {
        const product = products.get(item.productId);
        return {
          itemId: item.productId,
          name: item.productName ?? item.name ?? product?.name ?? '',
          detail: '',
          stock: Number(item.quantity ?? item.currentQuantity ?? 0),
          safetyStock: Number(item.safetyStock ?? product?.safetyStock ?? 0),
          unit: item.unit ?? product?.unit ?? '',
        };
      }),
      weeklyOrderAmount: Number(data.thisWeekOrderAmount ?? 0),
      weeklyOrderChangeRate: null,
      todaySalesRevenue: data.todaySalesRevenue != null ? Number(data.todaySalesRevenue) : null,
      weeklySales: [],
      unreadAlertsCount: data.unreadAlertsCount ?? 0,
    };
  },
};

/* ---------- 알림 ---------- */

export const alertsApi = {
  /** 안 읽은 알림 개수 (상단 종 배지). 응답이 숫자든 { count } 같은 객체든 숫자만 꺼냄 */
  async unreadCount(): Promise<number> {
    if (USE_MOCK) return mockResponse(() => (mockScenario() === 'empty' ? 0 : 2), 'session');
    const data = await request<unknown>('/alerts/unread-count');
    if (typeof data === 'number') return data;
    const value = data && typeof data === 'object' ? Object.values(data).find((entry) => typeof entry === 'number') : undefined;
    return typeof value === 'number' ? value : 0;
  },
};
