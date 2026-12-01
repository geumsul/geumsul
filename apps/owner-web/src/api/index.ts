/**
 * 화면에서 쓰는 API 함수 모음
 * - 화면은 여기 있는 함수만 부름 (fetch 직접 쓰거나 mocks import 하면 안 됨)
 * - USE_MOCK이면 mocks/ 데이터, 아니면 실제 백엔드로 요청
 * TODO: 백엔드 API 명세 나오면 경로(path)랑 요청 body 맞추기
 */
import type {
  DashboardSummary, DraftDetail, DraftStatus, DraftSummary, InventoryChange, InventoryItem, Item, ItemInput,
  OrderDetail, OrderSummary, ReceiveInput, SalesUploadResult, Store, StoreInput, User,
} from '../types';
import { ApiError, USE_MOCK, mockList, mockResponse, mockScenario, request, tokenStorage } from './client';
import { accountMock } from '../mocks/account';
import { itemsMock } from '../mocks/items';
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
  create: (input: StoreInput): Promise<Store> =>
    USE_MOCK ? mockResponse(() => accountMock.createStore(input)) : request('/stores', { method: 'POST', body: input }),
  update: (input: StoreInput): Promise<Store> =>
    USE_MOCK ? mockResponse(() => accountMock.updateStore(input)) : request('/stores/me', { method: 'PATCH', body: input }),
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
  /** 양식 CSV 내용. TODO: 백엔드가 양식 파일 주면 그걸로 바꾸기 */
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

export const ordersApi = {
  list: (): Promise<OrderSummary[]> => (USE_MOCK ? mockResponse(() => mockList(ordersMock.list())) : request('/orders')),
  get: (id: number): Promise<OrderDetail> => (USE_MOCK ? mockResponse(() => ordersMock.get(id)) : request(`/orders/${id}`)),
  receive: (id: number, input: ReceiveInput): Promise<OrderDetail> =>
    USE_MOCK ? mockResponse(() => ordersMock.receive(id, input)) : request(`/orders/${id}/receive`, { method: 'POST', body: input }),
};

/* ---------- 대시보드 ---------- */

export const dashboardApi = {
  summary: (): Promise<DashboardSummary> =>
    USE_MOCK ? mockResponse(() => dashboardMock.summary(mockScenario() === 'empty')) : request('/dashboard/summary'),
};
