/**
 * 화면에서 쓰는 API 함수 모음
 * - 화면은 여기 있는 함수만 부름 (fetch 직접 쓰거나 mocks import 하면 안 됨)
 * - USE_MOCK이면 mocks/ 데이터, 아니면 실제 백엔드로 요청
 * TODO: 백엔드 API 명세 나오면 경로(path)랑 요청 body 맞추기
 */
import type {
  DashboardSummary, DraftDetail, DraftStatus, DraftSummary, InventoryChange, InventoryItem, Item, ItemInput,
  Menu, MenuInput, OrderDetail, OrderStatus, OrderSummary, ReceiveInput, SalesUploadResult, Store, StoreInput, User,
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

/* ---------- 로그인 · 회원가입 ---------- */

type TokenResponse = { accessToken: string };

export const authApi = {
  async login(email: string, password: string) {
    const result = USE_MOCK
      ? await mockResponse(() => accountMock.login(), 'session')
      : await request<TokenResponse>('/auth/login', { method: 'POST', body: { email, password } });
    tokenStorage.set(result.accessToken);
  },
  async signup(input: { name: string; email: string; password: string }) {
    const result = USE_MOCK
      ? await mockResponse(() => accountMock.signup(input), 'session')
      : await request<TokenResponse>('/auth/signup', { method: 'POST', body: input });
    tokenStorage.set(result.accessToken);
  },
  me: (): Promise<User> => (USE_MOCK ? mockResponse(() => accountMock.me(), 'session') : request('/auth/me')),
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
  /** 내 매장. 아직 없으면 null */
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
    return USE_MOCK ? mockResponse(() => accountMock.createStore(body)) : request('/stores', { method: 'POST', body });
  },
  update: (input: StoreInput): Promise<Store> => {
    const body = { ...input, businessType: BUSINESS_TYPE };
    return USE_MOCK ? mockResponse(() => accountMock.updateStore(body)) : request('/stores/me', { method: 'PATCH', body });
  },
};

/* ---------- 품목 ---------- */

export type ItemOptions = { categories: string[]; units: string[]; suppliers: string[] };

export const itemsApi = {
  list: (): Promise<Item[]> => (USE_MOCK ? mockResponse(() => mockList(itemsMock.list())) : request('/items')),
  create: (input: ItemInput): Promise<Item> =>
    USE_MOCK ? mockResponse(() => itemsMock.create(input)) : request('/items', { method: 'POST', body: input }),
  /** 품목 추가 폼에서 고르는 값들 */
  async options(): Promise<ItemOptions> {
    if (USE_MOCK) return mockResponse(() => itemsMock.options());
    const suppliers = await request<{ name: string }[]>('/suppliers');
    return { ...itemsMock.options(), suppliers: suppliers.map((supplier) => supplier.name) };
  },
};

/* ---------- 메뉴 · 레시피 ---------- */
/*
 * 백엔드 #28 구조 기준: menus(메뉴) + menu_recipes(메뉴 1잔당 재료(product) 사용량)
 * 레시피는 줄 단위로 따로 등록·수정·삭제함. 화면에선 한 번에 저장하고, 여기서 바뀐 줄만 골라서 보냄
 * TODO: #28 API 나오면 주소랑 필드 이름 최종 확인
 *   GET    /menus                         메뉴 목록 (레시피 포함)
 *   GET    /menus/{id}                    메뉴 하나
 *   POST   /menus                         메뉴 추가 { name, category, price }
 *   PATCH  /menus/{id}                    메뉴 수정
 *   POST   /menus/{id}/recipes            재료 추가 { product_id, quantity }
 *   PATCH  /menus/{id}/recipes/{rid}      재료 사용량 수정 { quantity }
 *   DELETE /menus/{id}/recipes/{rid}      재료 빼기
 */

type MenuResponse = {
  id: number;
  name: string;
  category?: string;
  price?: number;
  recipes?: { id: number; productId: number; productName?: string; unit?: string; quantity: number }[];
};

const toMenu = (menu: MenuResponse): Menu => ({
  id: menu.id,
  name: menu.name,
  category: menu.category ?? '',
  price: menu.price ?? 0,
  recipe: (menu.recipes ?? []).map((line) => ({ id: line.id, itemId: line.productId, itemName: line.productName ?? '', unit: line.unit ?? '', quantity: line.quantity })),
});

/** 레시피 바뀐 줄만 보냄: 없어진 재료 삭제, 양 바뀐 재료 수정, 새 재료 추가 */
async function syncRecipes(menuId: number, before: Menu['recipe'], after: MenuInput['recipe']) {
  for (const line of before) {
    if (line.id !== undefined && !after.some((next) => next.itemId === line.itemId)) {
      await request(`/menus/${menuId}/recipes/${line.id}`, { method: 'DELETE' });
    }
  }
  for (const next of after) {
    const old = before.find((line) => line.itemId === next.itemId);
    if (!old) await request(`/menus/${menuId}/recipes`, { method: 'POST', body: { productId: next.itemId, quantity: next.quantity } });
    else if (old.id !== undefined && old.quantity !== next.quantity) await request(`/menus/${menuId}/recipes/${old.id}`, { method: 'PATCH', body: { quantity: next.quantity } });
  }
}

export const menusApi = {
  list: async (): Promise<Menu[]> =>
    USE_MOCK ? mockResponse(() => mockList(menusMock.list())) : (await request<MenuResponse[]>('/menus')).map(toMenu),
  async create(input: MenuInput): Promise<Menu> {
    if (USE_MOCK) return mockResponse(() => menusMock.create(input));
    const created = await request<MenuResponse>('/menus', { method: 'POST', body: { name: input.name, category: input.category, price: input.price } });
    await syncRecipes(created.id, [], input.recipe);
    return toMenu(await request<MenuResponse>(`/menus/${created.id}`));
  },
  /** 메뉴 수정. 원래 메뉴(menu)랑 비교해서 바뀐 레시피만 보냄 */
  async update(menu: Menu, input: MenuInput): Promise<Menu> {
    if (USE_MOCK) return mockResponse(() => menusMock.update(menu.id, input));
    await request(`/menus/${menu.id}`, { method: 'PATCH', body: { name: input.name, category: input.category, price: input.price } });
    await syncRecipes(menu.id, menu.recipe, input.recipe);
    return toMenu(await request<MenuResponse>(`/menus/${menu.id}`));
  },
};

/* ---------- 재고 ---------- */

export const inventoryApi = {
  list: (): Promise<InventoryItem[]> =>
    USE_MOCK ? mockResponse(() => mockList(inventoryMock.list())) : request('/inventory'),
  change: (input: InventoryChange): Promise<InventoryItem> => {
    if (USE_MOCK) return mockResponse(() => inventoryMock.change(input));
    const path = input.mode === 'dispose' ? '/inventory/waste' : '/inventory/adjust';
    return request(path, { method: 'POST', body: { itemId: input.itemId, quantity: input.quantity, memo: input.memo } });
  },
};

/* ---------- 판매 업로드 ---------- */

export const salesApi = {
  history: (): Promise<SalesUploadResult[]> =>
    USE_MOCK ? mockResponse(() => mockList(salesMock.history())) : request('/sales/uploads'),
  async upload(file: File): Promise<SalesUploadResult> {
    if (USE_MOCK) {
      const result = await salesMock.upload(file);
      return mockResponse(() => result);
    }
    const form = new FormData();
    form.append('file', file);
    return request('/sales/upload', { method: 'POST', body: form });
  },
  /** 메뉴 판매 CSV 양식. TODO: AI 쪽 샘플 형식 확정되면 맞추기 */
  template: () => SALES_CSV_TEMPLATE,
};

/* ---------- 발주 초안 ---------- */

export const draftsApi = {
  list: (): Promise<DraftSummary[]> =>
    USE_MOCK ? mockResponse(() => mockList(draftsMock.list())) : request('/order-drafts'),
  get: (id: number): Promise<DraftDetail> =>
    USE_MOCK ? mockResponse(() => draftsMock.get(id)) : request(`/order-drafts/${id}`),
  updateItem: (draftId: number, itemId: number, final: number): Promise<DraftDetail> =>
    USE_MOCK
      ? mockResponse(() => draftsMock.updateItem(draftId, itemId, final))
      : request(`/order-drafts/${draftId}/items/${itemId}`, { method: 'PATCH', body: { finalQty: final } }),
  decide: (id: number, status: Extract<DraftStatus, 'approved' | 'rejected'>): Promise<DraftDetail> =>
    USE_MOCK
      ? mockResponse(() => draftsMock.setStatus(id, status))
      : request(`/order-drafts/${id}/${status === 'approved' ? 'approve' : 'reject'}`, { method: 'POST' }),
};

/* ---------- 발주 · 입고 ---------- */

/** MVP는 부분 입고 안 보여줌. 백엔드가 partial 같은 다른 값 줘도 '발주됨'으로 맞춤 */
const normalizeStatus = <T extends { status: string }>(order: T) =>
  ({ ...order, status: (order.status === 'received' ? 'received' : 'ordered') as OrderStatus });

export const ordersApi = {
  list: async (): Promise<OrderSummary[]> =>
    (USE_MOCK ? await mockResponse(() => mockList(ordersMock.list())) : await request<OrderSummary[]>('/orders')).map(normalizeStatus),
  get: async (id: number): Promise<OrderDetail> =>
    normalizeStatus(USE_MOCK ? await mockResponse(() => ordersMock.get(id)) : await request<OrderDetail>(`/orders/${id}`)),
  /** 입고 확인 (받은 수량 기록하고 입고 완료) */
  receive: async (id: number, input: ReceiveInput): Promise<OrderDetail> =>
    normalizeStatus(USE_MOCK ? await mockResponse(() => ordersMock.receive(id, input)) : await request<OrderDetail>(`/orders/${id}/receive`, { method: 'POST', body: input })),
};

/* ---------- 대시보드 ---------- */

export const dashboardApi = {
  summary: (): Promise<DashboardSummary> =>
    USE_MOCK ? mockResponse(() => dashboardMock.summary(mockScenario() === 'empty')) : request('/dashboard/summary'),
};
