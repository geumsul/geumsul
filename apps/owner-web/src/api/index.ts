/**
 * 화면에서 쓰는 API 함수 모음
 * - 화면은 여기 있는 함수만 부름 (fetch 직접 쓰거나 mocks import 하면 안 됨)
 * - USE_MOCK이면 mocks/ 데이터, 아니면 실제 백엔드로 요청
 * - 서버 응답 모양이 화면 타입이랑 다른 건 여기 toXxx() 함수에서 맞춤 (#53)
 *   서버에 아직 없는 값은 null 또는 ''로 두고 화면에서 "-"로 보여줌
 * 서버 경로: server/app/api/v1/ (client.ts가 /api/v1 붙임)
 */
import type {
  DashboardSummary, DraftDetail, DraftGenerateResult, DraftItem, DraftStatus, DraftSummary, InventoryChange, InventoryItem, Item, ItemInput,
  Menu, MenuInput, ModelVersion, OrderDetail, OrderMonthSummary, OrderPeriod, OrderStatus, OrderSummary, SalesUploadColumns, SalesUploadPreview, SalesUploadResult, Store,
  MenuAlias, MenuSuggestion, UnmatchedMenu, StoreInput, Supplier, SupplierInput, User,
  DraftBasis, DraftEventFactor, StoreEvent, StoreEventInput, StoreEventType, // 매장 일정 (#142)
  ColdStartBasis, // 콜드스타트 기준 (#171)
} from '../types';
import { BUSINESS_TYPE } from '../constants';
import { ApiError, USE_MOCK, mockList, mockResponse, mockScenario, request, tokenStorage } from './client';
import { accountMock } from '../mocks/account';
import { itemsMock } from '../mocks/items';
import { suppliersMock } from '../mocks/suppliers';
import { menusMock } from '../mocks/menus';
import { inventoryMock } from '../mocks/inventory';
import { salesMock, SALES_CSV_TEMPLATE } from '../mocks/sales';
import { menuAliasesMock } from '../mocks/menuAliases';
import { draftsMock } from '../mocks/drafts';
import { ordersMock } from '../mocks/orders';
import { dashboardMock } from '../mocks/dashboard';
import { modelVersionsMock } from '../mocks/modelVersions';
import { storeEventsMock } from '../mocks/storeEvents';

export { ApiError, USE_MOCK, tokenStorage, mockScenario };
export type { MockScenario } from './client';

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

/* ---------- 거래처 ---------- */
/*
 * 서버 /suppliers (store_id는 안 보냄. 로그인한 사장님 매장으로 자동 지정)
 *   GET    /suppliers/       목록 (id 오름차순)
 *   POST   /suppliers/       추가 { name, contact_info?, order_deadline?("HH:MM"), min_order_quantity?(1 이상) }
 *   PUT    /suppliers/{id}   부분 수정 (보낸 필드만 바뀜)
 *   DELETE /suppliers/{id}   삭제. 그 거래처 쓰던 품목은 지워지지 않고 거래처 미지정(supplier_id null)이 됨
 * 서버는 같은 이름 거래처를 안 막아서 화면에서 막음 (SuppliersPage, SupplierModal)
 */

type SupplierResponse = { id: number; name: string; contactInfo?: string | null; orderDeadline?: string | null; minOrderQuantity?: number | null };

const toSupplier = (supplier: SupplierResponse): Supplier => ({
  id: supplier.id,
  name: supplier.name,
  contactInfo: supplier.contactInfo ?? null,
  orderDeadline: supplier.orderDeadline ? supplier.orderDeadline.slice(0, 5) : null, // "14:00:00"으로 와도 "14:00"만
  minOrderQuantity: Number(supplier.minOrderQuantity ?? 1),
});

/** 빈 칸은 null로 보냄 (서버 규칙: 연락처 100자, 마감 "HH:MM", 최소 주문 1 이상) */
const toSupplierBody = (input: SupplierInput) => ({
  name: input.name.trim(),
  contactInfo: input.contactInfo?.trim() || null,
  orderDeadline: input.orderDeadline || null,
  minOrderQuantity: input.minOrderQuantity,
});

export const suppliersApi = {
  list: async (): Promise<Supplier[]> =>
    USE_MOCK ? mockResponse(() => mockList(suppliersMock.list())) : (await request<SupplierResponse[]>('/suppliers/')).map(toSupplier),
  create: async (input: SupplierInput): Promise<Supplier> =>
    USE_MOCK ? mockResponse(() => suppliersMock.create(toSupplierBody(input))) : toSupplier(await request<SupplierResponse>('/suppliers/', { method: 'POST', body: toSupplierBody(input) })),
  update: async (id: number, input: SupplierInput): Promise<Supplier> =>
    USE_MOCK ? mockResponse(() => suppliersMock.update(id, toSupplierBody(input))) : toSupplier(await request<SupplierResponse>(`/suppliers/${id}`, { method: 'PUT', body: toSupplierBody(input) })),
  /** 삭제. 쓰던 품목은 거래처 미지정이 됨 */
  remove: async (id: number): Promise<void> => {
    if (USE_MOCK) { await mockResponse(() => suppliersMock.remove(id)); return; }
    await request(`/suppliers/${id}`, { method: 'DELETE' });
  },
};

/* ---------- 품목 (서버 products) ---------- */

type ProductResponse = {
  id: number;
  name: string;
  unit: string | null;
  category: string | null;
  unitPrice: number | null;
  packSize: number | null;
  safetyStock: number | null;
  leadTime: number | null;
  supplierId: number | null;
};
type OptionResponse = { value: string; label: string };
type ProductOptionsResponse = { units: OptionResponse[]; categories: OptionResponse[] };

const fetchSuppliers = () => request<SupplierResponse[]>('/suppliers/');
const fetchProducts = () => request<ProductResponse[]>('/products/');

/**
 * 단위·카테고리 선택지 (GET /products/options, 서버 고정값이라 한 번만 받음)
 * 서버 값(ea, bean) ↔ 화면 이름(개, 원두) 바꿀 때 씀
 */
let optionsCache: Promise<ProductOptionsResponse> | null = null;
async function productLabels() {
  optionsCache ??= request<ProductOptionsResponse>('/products/options').catch((error) => {
    optionsCache = null; // 실패하면 다음에 다시 받음
    throw error;
  });
  const { units, categories } = await optionsCache;
  const toLabel = (list: OptionResponse[]) => (value?: string | null) => (value ? list.find((option) => option.value === value)?.label ?? value : '');
  const toValue = (list: OptionResponse[]) => (label: string) => (label ? list.find((option) => option.label === label || option.value === label)?.value ?? null : null);
  return { units, categories, unitLabel: toLabel(units), categoryLabel: toLabel(categories), unitValue: toValue(units), categoryValue: toValue(categories) };
}
type ProductLabels = Awaited<ReturnType<typeof productLabels>>;

const toItem = (product: ProductResponse, supplier: string, labels: ProductLabels): Item => ({
  supplierId: product.supplierId ?? null,
  id: product.id,
  name: product.name,
  category: labels.categoryLabel(product.category),
  unit: labels.unitLabel(product.unit),
  packSize: product.packSize ?? null,
  unitPrice: product.unitPrice ?? null,
  safetyStock: Number(product.safetyStock ?? 0),
  leadTimeDays: product.leadTime ?? 0,
  supplier,
});

/**
 * 화면은 이름(개, 원두)으로 고름 → 서버엔 값(ea, bean)으로 보냄
 * 거래처는 id로 고름 (이름이 같은 거래처가 있어도 헷갈리지 않게). 미지정이면 null
 */
async function toProductBody(input: ItemInput) {
  const labels = await productLabels();
  return {
    name: input.name,
    unit: labels.unitValue(input.unit),
    category: labels.categoryValue(input.category),
    unitPrice: input.unitPrice,
    packSize: input.packSize,
    safetyStock: input.safetyStock,
    leadTime: input.leadTimeDays,
    supplierId: input.supplierId,
  };
}

export type ItemOptions = { categories: string[]; units: string[]; suppliers: Supplier[] };

export const itemsApi = {
  async list(): Promise<Item[]> {
    if (USE_MOCK) return mockResponse(() => mockList(itemsMock.list()));
    const [products, suppliers, labels] = await Promise.all([fetchProducts(), fetchSuppliers(), productLabels()]);
    const supplierName = new Map(suppliers.map((supplier) => [supplier.id, supplier.name]));
    return products.map((product) => toItem(product, product.supplierId != null ? supplierName.get(product.supplierId) ?? '' : '', labels));
  },
  async create(input: ItemInput): Promise<Item> {
    if (USE_MOCK) return mockResponse(() => itemsMock.create(input));
    const created = await request<ProductResponse>('/products/', { method: 'POST', body: await toProductBody(input) });
    return toItem(created, input.supplier, await productLabels());
  },
  /** 품목 수정 (PUT, 폼의 값 전체를 보냄) */
  async update(id: number, input: ItemInput): Promise<Item> {
    if (USE_MOCK) return mockResponse(() => itemsMock.update(id, input));
    const updated = await request<ProductResponse>(`/products/${id}`, { method: 'PUT', body: await toProductBody(input) });
    return toItem(updated, input.supplier, await productLabels());
  },
  /** 품목 삭제 (서버에선 논리 삭제). 판매 중인 메뉴 레시피에 쓰인 품목이면 409 → 서버 메시지 그대로 */
  remove: async (id: number): Promise<void> => {
    if (USE_MOCK) return mockResponse(() => itemsMock.remove(id));
    await request(`/products/${id}`, { method: 'DELETE' });
  },
  /** 품목 폼에서 고르는 값들. 카테고리·단위는 서버 선택지, 거래처는 거래처 목록 */
  async options(): Promise<ItemOptions> {
    if (USE_MOCK) return mockResponse(() => ({ ...itemsMock.options(), suppliers: mockList(suppliersMock.list()) }));
    const [suppliers, labels] = await Promise.all([fetchSuppliers(), productLabels()]);
    return {
      categories: labels.categories.map((option) => option.label),
      units: labels.units.map((option) => option.label),
      suppliers: suppliers.map(toSupplier),
    };
  },
};

/* ---------- 메뉴 · 레시피 ---------- */
/*
 * 서버 기준 (#55, #56)
 *   GET    /menus/        메뉴 목록 (recipe 포함)
 *   POST   /menus/        메뉴 추가 { name, price, recipe: [{ product_id, quantity }] }
 *   PUT    /menus/{id}    메뉴 수정. recipe는 통째로 바꿈 (보낸 목록이 새 레시피)
 *   DELETE /menus/{id}    판매 중지 (목록에서 빠짐)
 * 레시피 줄 단위 API는 없음. 분류(category)는 자유 입력 문자열 (#57)
 * 같은 이름 메뉴 있으면 409 → 서버 메시지 그대로 보여줌
 */

type MenuResponse = {
  id: number;
  name: string;
  category?: string | null;
  price?: number | null;
  recipe?: { id?: number; productId: number; productName?: string; unit?: string; quantity: number }[];
};

/** 레시피 줄의 재료 이름·단위는 서버가 줌 (단위는 화면 이름으로 바꿈) */
const toMenu = (menu: MenuResponse, labels: ProductLabels): Menu => ({
  id: menu.id,
  name: menu.name,
  category: menu.category ?? '',
  price: menu.price ?? null,
  recipe: (menu.recipe ?? []).map((line) => ({
    id: line.id,
    itemId: line.productId,
    itemName: line.productName ?? '(삭제된 재료)',
    unit: labels.unitLabel(line.unit),
    quantity: Number(line.quantity),
  })),
});

const toMenuBody = (input: MenuInput) => ({
  name: input.name,
  price: input.price,
  category: input.category || null, // 빈 값이면 분류 없음
  recipe: input.recipe.map((line) => ({ productId: line.itemId, quantity: line.quantity })),
});

export const menusApi = {
  async list(): Promise<Menu[]> {
    if (USE_MOCK) return mockResponse(() => mockList(menusMock.list()));
    const [menus, labels] = await Promise.all([request<MenuResponse[]>('/menus/'), productLabels()]);
    return menus.map((menu) => toMenu(menu, labels));
  },
  async create(input: MenuInput): Promise<Menu> {
    if (USE_MOCK) return mockResponse(() => menusMock.create(input));
    const [created, labels] = await Promise.all([request<MenuResponse>('/menus/', { method: 'POST', body: toMenuBody(input) }), productLabels()]);
    return toMenu(created, labels);
  },
  /** 메뉴 수정. 레시피 전체를 같이 보냄 */
  async update(menu: Menu, input: MenuInput): Promise<Menu> {
    if (USE_MOCK) return mockResponse(() => menusMock.update(menu.id, input));
    const [updated, labels] = await Promise.all([request<MenuResponse>(`/menus/${menu.id}`, { method: 'PUT', body: toMenuBody(input) }), productLabels()]);
    return toMenu(updated, labels);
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
  lastUpdated: string | null; // 한 번도 변동 없으면 null
  isLowStock?: boolean;
  unit?: string | null;
  safetyStock?: number;
};

const fetchInventory = () => request<InventoryResponse[]>('/inventory/');

export const inventoryApi = {
  /** 재고 목록. 이름·단위·안전재고·부족 여부 모두 서버가 줌 */
  async list(): Promise<InventoryItem[]> {
    if (USE_MOCK) return mockResponse(() => mockList(inventoryMock.list()));
    const [inventory, labels] = await Promise.all([fetchInventory(), productLabels()]);
    return inventory.map((row) => ({
      itemId: row.productId,
      name: row.productName,
      detail: '',
      stock: Number(row.quantity),
      unit: labels.unitLabel(row.unit),
      safetyStock: Number(row.safetyStock ?? 0),
      updatedAt: row.lastUpdated ?? null,
      isLow: row.isLowStock,
    }));
  },
  /**
   * 실사·폐기 (#31)
   *   실사: POST /inventory/stocktake { product_id, actual_quantity, notes? } → 서버가 차이 계산
   *   폐기: POST /inventory/adjust    { product_id, amount(음수), notes? }
   */
  async change(input: InventoryChange): Promise<InventoryItem> {
    if (USE_MOCK) return mockResponse(() => inventoryMock.change(input));
    const notes = input.memo.trim() || undefined; // 빈 메모는 안 보냄
    if (input.mode === 'dispose') {
      await request('/inventory/adjust', { method: 'POST', body: { productId: input.itemId, amount: -input.quantity, notes } });
    } else {
      await request('/inventory/stocktake', { method: 'POST', body: { productId: input.itemId, actualQuantity: input.quantity, notes } });
    }
    // 서버 응답은 수량만 줘서 목록 다시 받아서 그 품목 찾음
    const updated = (await inventoryApi.list()).find((item) => item.itemId === input.itemId);
    if (!updated) throw new ApiError(404, '품목을 찾을 수 없어요.');
    return updated;
  },
};

/* ---------- 판매 업로드 ---------- */

/**
 * 업로드 결과·이력 (#29, #54)
 *   POST /sales/upload: 잘못된 줄이 있으면 200 + saved=false + failures (아무것도 저장 안 함)
 *                       파일 형식·재고 부족 같은 에러는 400 → 메시지만 보여줌
 *   GET  /sales/uploads: 같은 모양에서 failures만 없음
 */
type SalesUploadResponse = {
  id: number;
  fileName: string;
  uploadedAt: string;
  saved: boolean;
  total: number;
  success: number;
  failed: number;
  failures?: { row: number; content: string; reason: string; hint: string }[];
  unmatched?: UnmatchedMenu[]; // #174, 업로드 응답에만 있음
  // #185, 업로드 응답에만 있음. unit 은 서버 값(ml, ea ...) → upload() 에서 화면 단위로 바꿈
  warnings?: { productId: number; productName: string; unit: string | null; recordedStock: number; required: number; shortage: number }[];
};

const toUploadResult = (result: SalesUploadResponse): SalesUploadResult => ({
  id: result.id,
  fileName: result.fileName,
  uploadedAt: result.uploadedAt,
  total: result.total,
  success: result.success,
  failed: result.failed,
  failures: result.failures ?? [],
  rejected: !result.saved,
  unmatched: result.unmatched ?? [],
  warnings: [],
});

export const salesApi = {
  async history(): Promise<SalesUploadResult[]> {
    if (USE_MOCK) return mockResponse(() => mockList(salesMock.history()));
    return (await request<SalesUploadResponse[]>('/sales/uploads')).map(toUploadResult);
  },
  /** 업로드 전 미리보기: 열 이름 + 앞 5줄 + 자동 추천 열 (#173). 저장 안 함 */
  async preview(file: File): Promise<SalesUploadPreview> {
    if (USE_MOCK) {
      const preview = await salesMock.preview(file);
      return mockResponse(() => preview);
    }
    const form = new FormData();
    form.append('file', file);
    return request<SalesUploadPreview>('/sales/upload/preview', { method: 'POST', body: form });
  },
  /** columns: 고른 열 이름 (#173). null인 항목은 안 보냄 → 서버가 기존 열 이름으로 자동 */
  async upload(file: File, columns?: SalesUploadColumns): Promise<SalesUploadResult> {
    if (USE_MOCK) {
      const result = await salesMock.upload(file, columns);
      return mockResponse(() => result);
    }
    const form = new FormData();
    form.append('file', file);
    if (columns?.dateColumn) form.append('date_column', columns.dateColumn);
    if (columns?.menuColumn) form.append('menu_column', columns.menuColumn);
    if (columns?.quantityColumn) form.append('quantity_column', columns.quantityColumn);
    const response = await request<SalesUploadResponse>('/sales/upload', { method: 'POST', body: form });
    const result = toUploadResult(response);
    if (response.warnings?.length) {
      // 재고 부족 경고 (#185): 단위는 품목 옵션 라벨로 (못 받으면 서버 값 그대로)
      const labels = await productLabels().catch(() => null);
      result.warnings = response.warnings.map((warning) => ({
        ...warning,
        recordedStock: Number(warning.recordedStock),
        required: Number(warning.required),
        shortage: Number(warning.shortage),
        unit: labels ? labels.unitLabel(warning.unit) : warning.unit ?? '',
      }));
    }
    return result;
  },
  /** 메뉴 판매 CSV 양식 (판매일자,메뉴명,판매수량). 서버 #29 형식과 같음 */
  template: () => SALES_CSV_TEMPLATE,
};

/* ---------- POS 메뉴 이름(별칭) 연결 (#174) ---------- */

export const menuAliasesApi = {
  /** 별칭 목록. menuId를 주면 그 메뉴 것만 */
  async list(menuId?: number): Promise<MenuAlias[]> {
    if (USE_MOCK) return mockResponse(() => mockList(menuAliasesMock.list(menuId)));
    return request<MenuAlias[]>(menuId === undefined ? '/menu-aliases/' : `/menu-aliases/?menu_id=${menuId}`);
  },
  /** 사장님이 확인한 (POS 이름 → 메뉴) 저장. 같은 이름(대소문자·앞뒤 공백 무시)이 있으면 고른 메뉴로 바뀜 */
  save: (items: { alias: string; menuId: number }[]): Promise<MenuAlias[]> =>
    USE_MOCK ? mockResponse(() => menuAliasesMock.save(items)) : request<MenuAlias[]>('/menu-aliases/', { method: 'POST', body: { items } }),
  async remove(id: number): Promise<void> {
    if (USE_MOCK) { await mockResponse(() => menuAliasesMock.remove(id)); return; }
    await request(`/menu-aliases/${id}`, { method: 'DELETE' });
  },
  /** 미매칭 이름 추천 (저장 안 함) */
  async suggest(names: string[]): Promise<MenuSuggestion[]> {
    if (USE_MOCK) return mockResponse(() => menuAliasesMock.suggest(names));
    return (await request<{ suggestions: MenuSuggestion[] }>('/menu-aliases/suggest', { method: 'POST', body: { names } })).suggestions;
  },
};

/* ---------- 발주 초안 ---------- */

/** 초안·발주 품목 공통: 품목명·단위·거래처·단가·금액은 서버가 줌 (#54) */
type DraftItemResponse = {
  id: number;
  productId: number;
  productName?: string | null;
  unit?: string | null;
  supplierName?: string | null;
  suggestedQuantity: number;
  adjustedQuantity: number | null;
  // 계산 근거 (#65). 예측 기반 생성(/order-drafts/generate) 초안만 값이 있고, 수동·예전 초안은 null
  forecastQty?: number | null;
  currentStock?: number | null;
  // 예측 근거 (#65, predict_reason 대체)
  explanation?: { factors?: DraftFactorResponse[]; coldStart?: boolean; coldStartBasis?: ColdStartBasis[] } | null;
  unitPrice?: number | null;
  packSize?: number | null;
  // 초안 재생성 때 추천값이 바뀌어 수정값이 초기화됐으면 true + 예전 수정값 (#78, #85)
  adjustmentReset?: boolean | null;
  previousAdjustedQuantity?: number | null;
};
type DraftResponse = {
  id: number; status: string; createdAt: string; itemCount?: number; totalAmount?: number | null; items?: DraftItemResponse[];
  // 초안에 쓴 예측 모델 (#119). 여러 모델 섞임·예전 초안·더미 초안이면 null
  modelName?: string | null; modelVersion?: string | null; algorithm?: string | null;
};

/**
 * 예측 근거 요인 하나. feature가 menu:* 면 원래 AI 예측, event:* 면 매장 일정 요인 (#141)
 * 일정 요인에만 eventType·eventDate·category·menuQty 가 있음
 */
type DraftFactorResponse = {
  feature: string; label: string; effect?: number | null;
  eventType?: string | null; eventDate?: string | null; category?: string | null; menuQty?: number | null;
};

const EVENT_TYPES: StoreEventType[] = ['GROUP_ORDER', 'EVENT', 'CLOSED'];

/** 추천 근거 (#142): menu:* effect 합 = 예측 재료량, event:* = 일정 요인. 둘 다 없으면 undefined */
function draftBasis(explanation: DraftItemResponse['explanation']): DraftBasis | undefined {
  const factors = explanation?.factors ?? [];
  const menu = factors.filter((factor) => factor.feature.startsWith('menu:') && typeof factor.effect === 'number');
  const events: DraftEventFactor[] = factors.filter((factor) => factor.feature.startsWith('event:')).map((factor) => {
    const raw = (factor.eventType ?? factor.feature.slice('event:'.length)).toUpperCase() as StoreEventType;
    return {
      type: EVENT_TYPES.includes(raw) ? raw : 'EVENT',
      label: factor.label,
      effect: Number(factor.effect ?? 0),
      menuQty: factor.menuQty ?? null,
      eventDate: factor.eventDate ?? null,
      category: factor.category ?? null,
    };
  });
  if (!menu.length && !events.length) return undefined;
  return { forecast: menu.length ? menu.reduce((sum, factor) => sum + Number(factor.effect), 0) : null, events };
}

/** 수정값 초기화 여부 (서버 adjustment_reset, #78) */
const isReset = (line: DraftItemResponse) => !!line.adjustmentReset;

const toDraftSummary = (draft: DraftResponse): DraftSummary => ({
  id: draft.id,
  targetDate: null, // 서버에 입고 예정일 없음 → 생성일로 보여줌
  createdAt: draft.createdAt,
  itemCount: draft.itemCount ?? draft.items?.length ?? 0,
  amount: draft.totalAmount ?? null,
  status: lower<DraftStatus>(draft.status),
  // 목록 응답에 품목이 있으면 초기화된 품목 수 셈 (없으면 목록엔 안 보여주고 상세에서만 안내)
  resetCount: draft.items ? draft.items.filter(isReset).length : undefined,
  model: draft.modelName ? { name: draft.modelName, version: draft.modelVersion ?? null, algorithm: draft.algorithm ?? null } : null,
});

/** 예측 근거 글: explanation.factors 의 label 을 이어 붙임 (#65). 콜드 스타트면 안내 문구 추가 */
function explanationText(explanation: DraftItemResponse['explanation']): string | undefined {
  // 일정 요인(event:*)은 근거 줄에 따로 보여줘서 여기선 뺌 (#142)
  const labels = (explanation?.factors ?? []).filter((factor) => !factor.feature.startsWith('event:')).map((factor) => factor.label).filter((label) => !!label);
  // 콜드스타트 기준(#171)이 있으면 근거 패널에 따로 보여줘서 일반 안내는 뺌
  if (explanation?.coldStart && !explanation.coldStartBasis?.length) labels.push('판매 이력이 적어 추정한 값이에요');
  return labels.length ? labels.join(' · ') : undefined;
}

/** 초안 상세: 현재고는 초안의 current_stock(#65), 없으면(수동·예전 초안) 재고 목록에서 붙임 */
async function fetchDraft(id: number): Promise<DraftDetail> {
  const [draft, inventory, labels] = await Promise.all([request<DraftResponse>(`/order-drafts/${id}`), fetchInventory(), productLabels()]);
  const stockOf = new Map(inventory.map((row) => [row.productId, Number(row.quantity)]));
  const items: DraftItem[] = (draft.items ?? []).map((line) => {
    const recommended = Number(line.suggestedQuantity);
    return {
      id: line.id,
      productId: line.productId,
      name: line.productName ?? `품목 #${line.productId}`,
      detail: '',
      stock: line.currentStock != null ? Number(line.currentStock) : stockOf.get(line.productId) ?? null,
      demand: line.forecastQty != null ? Number(line.forecastQty) : null, // 기간 내 예측 재료 수요 (#65)
      recommended,
      final: line.adjustedQuantity != null ? Number(line.adjustedQuantity) : recommended,
      unit: labels.unitLabel(line.unit),
      supplier: line.supplierName ?? '',
      price: line.unitPrice ?? null,
      packSize: line.packSize ?? null,
      factors: [],
      reason: explanationText(line.explanation),
      basis: draftBasis(line.explanation),
      coldStart: line.explanation?.coldStartBasis?.length ? line.explanation.coldStartBasis : undefined,
      adjustmentReset: isReset(line),
      previousAdjusted: line.previousAdjustedQuantity != null ? Number(line.previousAdjustedQuantity) : null,
    };
  });
  return { ...toDraftSummary(draft), items };
}

/** POST /order-drafts/generate 응답 (#65, #78) */
type DraftGenerateResponse = {
  message: string;
  created: boolean;
  draft: DraftResponse | null;
  skippedMenus?: { menuId: number; menuName: string }[];
  resetItemIds?: number[];
  warnings?: { code: string; eventDate?: string | null; eventIds?: number[] | null; message: string }[]; // #141
};

export const draftsApi = {
  /**
   * AI 초안 새로 만들기 (#93). body 없이 보냄
   * 오늘 대기(PENDING) 초안이 있으면 서버가 새로 안 만들고 갱신함 (추천이 바뀐 품목은 고친 수량 초기화, #78)
   */
  async generate(): Promise<DraftGenerateResult> {
    if (USE_MOCK) return mockResponse(() => draftsMock.generate(mockScenario() === 'empty'));
    const result = await request<DraftGenerateResponse>('/order-drafts/generate', { method: 'POST' });
    return {
      message: result.message,
      created: result.created,
      draftId: result.draft?.id ?? null,
      skippedMenus: (result.skippedMenus ?? []).map((menu) => menu.menuName),
      resetCount: result.resetItemIds?.length ?? 0,
      warnings: (result.warnings ?? []).map((warning) => ({ code: warning.code, eventDate: warning.eventDate ?? null, eventIds: warning.eventIds ?? [], message: warning.message })),
    };
  },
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
  /**
   * 초안 품목 행에서 바로 거래처 지정. 실제로는 그 품목(products)의 거래처를 바꿈
   * 품목 수정은 폼 값 전체를 보내는 방식이라 지금 품목 정보를 받아서 거래처만 바꿔 보냄
   */
  async assignSupplier(draftId: number, productId: number, supplierId: number): Promise<DraftDetail> {
    const item = (await itemsApi.list()).find((entry) => entry.id === productId);
    if (!item) throw new ApiError(404, '품목을 찾을 수 없어요. 품목 관리에서 확인해주세요.');
    await itemsApi.update(productId, { ...item, supplierId });
    return draftsApi.get(draftId);
  },
  async decide(id: number, status: Extract<DraftStatus, 'approved' | 'rejected'>): Promise<DraftDetail> {
    if (USE_MOCK) return mockResponse(() => draftsMock.setStatus(id, status));
    await request(`/order-drafts/${id}/${status === 'approved' ? 'approve' : 'reject'}`, { method: 'POST' });
    return fetchDraft(id);
  },
};

/* ---------- 발주 · 입고 ---------- */

type OrderItemResponse = {
  id: number; productId: number; quantity: number; productName?: string | null; unit?: string | null; supplierName?: string | null; unitPrice?: number | null;
  expectedArrivalDate?: string | null; // 품목별 입고 예정일 (#95)
};
type OrderResponse = {
  id: number; status: string; createdAt: string; itemCount?: number; totalAmount?: number | null; items?: OrderItemResponse[];
  // 입고 예정일 (#95): 서버가 발주일 + 리드타임으로 계산, 품목이 여러 개면 가장 늦은 품목 기준. null이면 "-"
  expectedArrivalDate?: string | null;
};

/** 서버 DELIVERED → 입고 완료, 나머지(ORDERED 등)는 발주됨 */
const toOrderStatus = (status: string): OrderStatus => (status.toUpperCase() === 'DELIVERED' ? 'received' : 'ordered');

/** 발주 거래처: 품목 거래처가 한 곳이면 그 이름, 여러 곳이면 "A 외 n곳" (#65에서 거래처별 발주로 나뉘기 전까지) */
function supplierText(items: OrderItemResponse[]) {
  const names = [...new Set(items.map((item) => item.supplierName).filter((name): name is string => !!name))];
  return names.length <= 1 ? names[0] ?? '' : `${names[0]} 외 ${names.length - 1}곳`;
}

const toOrderSummary = (order: OrderResponse): OrderSummary => ({
  id: order.id,
  orderedAt: order.createdAt,
  supplier: supplierText(order.items ?? []),
  itemCount: order.itemCount ?? order.items?.length ?? null,
  amount: order.totalAmount ?? null,
  status: toOrderStatus(order.status),
  expectedDate: order.expectedArrivalDate ? order.expectedArrivalDate.slice(0, 10) : null,
});

async function fetchOrder(id: number): Promise<OrderDetail> {
  const [order, labels] = await Promise.all([request<OrderResponse>(`/orders/${id}`), productLabels()]);
  const summary = toOrderSummary(order);
  const items = (order.items ?? []).map((line) => {
    const ordered = Number(line.quantity);
    return {
      id: line.id,
      name: line.productName ?? `품목 #${line.productId}`,
      detail: '',
      ordered,
      received: summary.status === 'received' ? ordered : 0,
      unit: labels.unitLabel(line.unit),
      price: line.unitPrice ?? null,
      expectedDate: line.expectedArrivalDate ? line.expectedArrivalDate.slice(0, 10) : null,
    };
  });
  return { ...summary, itemCount: items.length, items };
}

/** MVP는 부분 입고 안 보여줌. mock이 다른 값 줘도 '발주됨'으로 맞춤 */
const normalizeStatus = <T extends { status: string }>(order: T) =>
  ({ ...order, status: (order.status === 'received' ? 'received' : 'ordered') as OrderStatus });

/** 기간 쿼리 (?from=&to=). 비어 있는 쪽은 안 보냄 */
const periodQuery = (period?: OrderPeriod) => {
  const params = new URLSearchParams();
  if (period?.from) params.set('from', period.from);
  if (period?.to) params.set('to', period.to);
  const query = params.toString();
  return query ? `?${query}` : '';
};

export const ordersApi = {
  /** 발주 목록. period 주면 그 기간 발주만 (GET /orders?from=&to=, #120). from > to 면 서버 400 */
  list: async (period?: OrderPeriod): Promise<OrderSummary[]> =>
    USE_MOCK
      ? (await mockResponse(() => mockList(ordersMock.list(period)))).map(normalizeStatus)
      : (await request<OrderResponse[]>(`/orders/${periodQuery(period)}`)).map(toOrderSummary),
  /** 이번 달(한국 시간) 발주 건수·금액·입고 대기 (GET /orders/summary, #120) */
  summary: async (): Promise<OrderMonthSummary> =>
    USE_MOCK ? mockResponse(() => ordersMock.summary(mockScenario() === 'empty')) : request<OrderMonthSummary>('/orders/summary'),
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

/** GET /dashboard/summary 중 화면에서 쓰는 필드 (#54) */
type DashboardResponse = {
  pendingDraftsCount: number;
  todayDraft: { id: number; itemCount: number; amount: number | null; status: string } | null;
  lowStockCount: number;
  shortages: { itemId: number; name: string; stock: number; safetyStock: number; unit: string | null }[];
  weeklyOrderAmount: number | null;
  weeklyOrderChangeRate: number | null;
  weeklySales: { date: string; amount: number }[];
  todaySalesRevenue: number;
  unreadAlertsCount: number;
};

export const dashboardApi = {
  async summary(): Promise<DashboardSummary> {
    if (USE_MOCK) return mockResponse(() => dashboardMock.summary(mockScenario() === 'empty'));
    const [data, labels] = await Promise.all([request<DashboardResponse>('/dashboard/summary'), productLabels()]);
    return {
      pendingDraftsCount: data.pendingDraftsCount,
      todayDraft: data.todayDraft ? { ...data.todayDraft, status: lower<DraftStatus>(data.todayDraft.status) } : null,
      lowStockCount: data.lowStockCount,
      shortages: data.shortages.map((item) => ({
        itemId: item.itemId,
        name: item.name,
        detail: '',
        stock: Number(item.stock),
        safetyStock: Number(item.safetyStock),
        unit: labels.unitLabel(item.unit),
      })),
      weeklyOrderAmount: data.weeklyOrderAmount,
      weeklyOrderChangeRate: data.weeklyOrderChangeRate,
      todaySalesRevenue: data.todaySalesRevenue,
      weeklySales: data.weeklySales,
      unreadAlertsCount: data.unreadAlertsCount,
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

/* ---------- 예측 성능 (#108) ---------- */

export const modelVersionsApi = {
  /**
   * 모델 버전 목록 (최신순, 없으면 []). 같은 이름의 옛 버전도 같이 옴 → 화면에서 isActive만 씀
   * name 주면 그 모델만 (?name=menu_demand_lgbm_global)
   */
  list: async (name?: string): Promise<ModelVersion[]> => {
    if (USE_MOCK) return mockResponse(() => mockList(modelVersionsMock.list(name)));
    const query = name ? `?name=${encodeURIComponent(name)}` : '';
    return request<ModelVersion[]>(`/model-versions/${query}`);
  },
  /**
   * 그 모델의 지금 쓰는(is_active) 버전 평균 오차 WAPE (#122). 0.149 = 평균 14.9% 빗나감
   * 활성 버전이 없거나 metrics.wape가 아직 없으면(#112 적재 전) null → "-"
   */
  activeWape: async (name: string): Promise<number | null> => {
    const wape = (await modelVersionsApi.list(name)).find((model) => model.name === name && model.isActive)?.metrics?.wape;
    return typeof wape === 'number' && Number.isFinite(wape) ? wape : null;
  },
};

/* ---------- 매장 일정 (#141/#142) ---------- */

/** 일정 등록 body: 유형에 맞는 칸만 (휴무에 category·quantity·multiplier 보내면 422) */
const eventBody = (input: StoreEventInput) => {
  const body: Record<string, unknown> = { eventDate: input.eventDate, eventType: input.eventType };
  if (input.eventType !== 'CLOSED') body.category = input.category;
  if (input.eventType === 'GROUP_ORDER') body.quantity = input.quantity;
  if (input.eventType === 'EVENT') body.multiplier = input.multiplier;
  if (input.memo?.trim()) body.memo = input.memo.trim();
  return body;
};

export const storeEventsApi = {
  /** 일정 목록 (날짜순). from·to 는 YYYY-MM-DD, 없으면 그쪽 제한 없음. from > to 면 서버 400 */
  list: async (period?: { from?: string | null; to?: string | null }): Promise<StoreEvent[]> => {
    if (USE_MOCK) return mockResponse(() => mockList(storeEventsMock.list(period)));
    const params = new URLSearchParams();
    if (period?.from) params.set('from', period.from);
    if (period?.to) params.set('to', period.to);
    const query = params.toString();
    return request<StoreEvent[]>(`/store-events/${query ? `?${query}` : ''}`);
  },
  /** 일정 등록 (201). 판매 중인 메뉴가 없는 분류면 400, 유형에 안 맞는 칸이면 422 → 서버 detail 그대로 보여줌 */
  create: (input: StoreEventInput): Promise<StoreEvent> =>
    USE_MOCK ? mockResponse(() => storeEventsMock.create(input)) : request<StoreEvent>('/store-events/', { method: 'POST', body: eventBody(input) }),
  /** 일정 삭제 */
  remove: async (id: number): Promise<void> => {
    if (USE_MOCK) return mockResponse(() => storeEventsMock.remove(id));
    await request(`/store-events/${id}`, { method: 'DELETE' });
  },
};
