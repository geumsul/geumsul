/**
 * API 공통 설정
 * - VITE_USE_MOCK: true(기본값)면 mock, false면 실제 백엔드로 요청
 * - VITE_API_BASE_URL: 백엔드 주소 (기본 http://localhost:8000). /api/v1은 여기서 붙임
 *   "/" 이면 지금 접속한 주소의 /api/v1 을 부름 (EC2: Caddy 가 /api 를 서버로 보냄, #153)
 * 화면 코드는 여기 말고 api/ 안의 함수(itemsApi.list 같은 거)만 부르면 됨
 */

export const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
/** 서버 API는 전부 /api/v1 아래 있음. 목록·생성 경로는 끝에 / 붙여서 불러야 307 리다이렉트 안 생김 */
const API_PREFIX = '/api/v1';

/** API 에러. 화면에서 message 그대로 보여주면 됨 */
export class ApiError extends Error {
  status: number;
  /** 서버가 준 detail 원본 (CSV 에러 행 목록처럼 화면에서 따로 쓸 때) */
  detail: unknown;
  constructor(status: number, message: string, detail: unknown = null) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

/* ---------- 토큰 저장 ---------- */

const TOKEN_KEY = 'orderfit.accessToken';

// localStorage가 막힌 환경도 있어서 try/catch로 감쌈
export const tokenStorage = {
  get(): string | null {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  set(token: string) {
    try { localStorage.setItem(TOKEN_KEY, token); } catch { /* 저장 못 해도 진행 */ }
  },
  clear() {
    try { localStorage.removeItem(TOKEN_KEY); } catch { /* 무시 */ }
  },
};

/* ---------- snake_case ↔ camelCase ---------- */

const toCamel = (key: string) => key.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());
const toSnake = (key: string) => key.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`);

function convertKeys(value: unknown, convert: (key: string) => string): unknown {
  if (Array.isArray(value)) return value.map((entry) => convertKeys(entry, convert));
  if (value && typeof value === 'object' && !(value instanceof FormData) && !(value instanceof Blob)) {
    return Object.fromEntries(Object.entries(value).map(([key, entry]) => [convert(key), convertKeys(entry, convert)]));
  }
  return value;
}

/**
 * 숫자 필드인데 문자열로 온 값을 숫자로 바꿈
 * DB 수량이 numeric(12,3)이라 FastAPI가 "18.000"처럼 문자열로 줄 수 있음
 * (그대로 두면 재고 비교가 틀리고 화면에 2400.000 g처럼 나옴)
 */
const NUMERIC_KEYS = new Set([
  'quantity', 'stock', 'safetyStock', 'demand', 'recommended', 'final', 'ordered', 'received',
  'price', 'amount', 'total', 'success', 'failed', 'itemCount', 'leadTimeDays', 'value',
  'weeklyOrderAmount', 'weeklyOrderChangeRate', 'temperature',
  // 서버 필드 (#53)
  'leadTime', 'suggestedQuantity', 'adjustedQuantity', 'currentQuantity', 'totalRows', 'created', 'updated',
  'thisWeekOrderAmount', 'thisWeekOrderQuantity', 'todaySalesRevenue',
  // numeric 컬럼이라 "1000.000"처럼 올 수 있는 것들 (묶음 단위·단가·합계·최소 주문 수량)
  'packSize', 'unitPrice', 'totalAmount', 'actualQuantity', 'minOrderQuantity',
  'previousAdjustedQuantity', 'adjustedBaseQuantity', 'forecastQty', 'currentStock',
  'orderCount', 'pendingCount', // 발주 이번 달 집계 (#124)
]);

function fromServer(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(fromServer);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([key, entry]) => {
      const name = toCamel(key);
      const parsed = NUMERIC_KEYS.has(name) && typeof entry === 'string' && /^-?\d+(\.\d+)?$/.test(entry) ? Number(entry) : fromServer(entry);
      return [name, parsed];
    }));
  }
  return value;
}

/* ---------- 실제 요청 ---------- */

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown; // 객체면 JSON으로, FormData면 그대로 보냄
};

/**
 * 백엔드로 요청 보냄. 토큰 있으면 Authorization 헤더 자동으로 붙임
 * TODO: 401 나오면 refresh 토큰으로 재발급 받기 (백엔드 refresh API 나오면)
 */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = tokenStorage.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  let body: BodyInit | undefined;
  if (options.body instanceof FormData) {
    body = options.body;
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(convertKeys(options.body, toSnake));
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${API_PREFIX}${path}`, { method: options.method ?? 'GET', headers, body });
  } catch {
    throw new ApiError(0, '서버에 연결할 수 없어요. 인터넷 연결이나 서버 상태를 확인해주세요.');
  }

  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    // FastAPI는 에러 메시지를 detail에 넣어줌
    const detail = data && typeof data === 'object' && 'detail' in data ? (data as { detail: unknown }).detail : null;
    // 422면 detail이 배열로 옴 ([{ msg, loc }]). 첫 번째 msg 보여줌
    const firstMsg = Array.isArray(detail) && detail[0] && typeof detail[0] === 'object' && 'msg' in detail[0] ? String((detail[0] as { msg: unknown }).msg) : null;
    const message = typeof detail === 'string' ? detail : firstMsg ? `입력값을 확인해주세요. (${firstMsg})` : `요청을 처리하지 못했어요. (${response.status})`;
    if (response.status === 401) tokenStorage.clear();
    throw new ApiError(response.status, message, detail);
  }
  return fromServer(data) as T;
}

/* ---------- mock 전용 도우미 ---------- */

/**
 * 주소창에 ?mock=empty / ?mock=error / ?mock=slow 붙이면 상태 화면 확인 가능
 *   empty: 목록이 다 비어있음  error: 요청이 다 실패함  slow: 3초 기다림
 */
export type MockScenario = 'normal' | 'empty' | 'error' | 'slow';

export function mockScenario(): MockScenario {
  const value = new URLSearchParams(window.location.search).get('mock');
  return value === 'empty' || value === 'error' || value === 'slow' ? value : 'normal';
}

/**
 * mock 응답. 진짜 서버처럼 잠깐 기다렸다가 돌려줌
 * kind가 'session'이면 (로그인, 내 정보) error/empty 시나리오 무시함. 그래야 로그인하고 화면 확인 가능
 */
export async function mockResponse<T>(make: () => T, kind: 'data' | 'session' = 'data'): Promise<T> {
  const scenario = mockScenario();
  await new Promise((resolve) => setTimeout(resolve, scenario === 'slow' ? 3000 : 250));
  if (scenario === 'error' && kind === 'data') throw new ApiError(500, '(mock) 서버에서 에러가 났어요.');
  // 원본 mock 데이터 안 건드리게 복사해서 줌
  return structuredClone(make());
}

/** empty 시나리오면 빈 배열 줌 */
export function mockList<T>(list: T[]): T[] {
  return mockScenario() === 'empty' ? [] : list;
}
