import type { OrderDetail, OrderMonthSummary, OrderPeriod, OrderSummary } from '../types';
import { at, day } from './time';
import { inventoryMock } from './inventory';

const orders: OrderDetail[] = [
  {
    id: 103, orderedAt: at(0, 9, 24), supplier: '빈스로스터리', expectedDate: null, status: 'ordered', itemCount: 0, amount: 0,
    items: [
      { id: 1, name: '원두 (하우스 블렌드)', detail: '1봉 = 1,000g', ordered: 5000, received: 0, unit: 'g', price: 28, expectedDate: day(2) },
      { id: 2, name: '디카페인 원두', detail: '1봉 = 500g', ordered: 1000, received: 0, unit: 'g', price: 34, expectedDate: day(3) },
    ],
  },
  {
    id: 101, orderedAt: at(-1, 10, 12), supplier: '패키지몰', expectedDate: null, status: 'received', itemCount: 0, amount: 0,
    items: [{ id: 5, name: '핫컵 12oz', detail: '1박스 = 1,000개', ordered: 1000, received: 1000, unit: '개', price: 70, expectedDate: day(1) }],
  },
  {
    id: 100, orderedAt: at(-1, 10, 12), supplier: '브레드팩토리', expectedDate: null, status: 'received', itemCount: 0, amount: 0,
    items: [{ id: 6, name: '크루아상', detail: '1박스 = 20개', ordered: 20, received: 20, unit: '개', price: 1400, expectedDate: day(0) }],
  },
  {
    // 입고 예정일 지난 미입고 예시 (#95)
    id: 99, orderedAt: at(-3, 9, 24), supplier: '서울우유대리점', expectedDate: null, status: 'ordered', itemCount: 0, amount: 0,
    items: [
      { id: 3, name: '우유', detail: '1팩 = 1,000ml', ordered: 9000, received: 0, unit: 'ml', price: 3, expectedDate: day(-2) },
      { id: 4, name: '휘핑크림', detail: '1팩 = 500ml', ordered: 1000, received: 0, unit: 'ml', price: 9, expectedDate: day(-2) },
    ],
  },
  // 지난 달쯤 발주 (조회 기간 "지난 달·최근 3개월" 확인용, #124)
  {
    id: 92, orderedAt: at(-33, 9, 10), supplier: '빈스로스터리', expectedDate: null, status: 'received', itemCount: 0, amount: 0,
    items: [{ id: 7, name: '원두 (하우스 블렌드)', detail: '1봉 = 1,000g', ordered: 4000, received: 4000, unit: 'g', price: 28, expectedDate: day(-31) }],
  },
  {
    id: 88, orderedAt: at(-40, 14, 30), supplier: '카페유통', expectedDate: null, status: 'received', itemCount: 0, amount: 0,
    items: [{ id: 8, name: '바닐라 시럽', detail: '1병 = 1,000ml', ordered: 2000, received: 2000, unit: 'ml', price: 12, expectedDate: day(-37) }],
  },
];

/** 발주일(한국 날짜) YYYY-MM-DD */
const orderDate = (order: OrderDetail) => order.orderedAt.slice(0, 10);
const inPeriod = (order: OrderDetail, period?: OrderPeriod) =>
  (!period?.from || orderDate(order) >= period.from) && (!period?.to || orderDate(order) <= period.to);

/** 발주 입고 예정일 = 품목 중 가장 늦은 날 (서버 expected_arrival_date 와 같은 기준, #95) */
const latest = (dates: (string | null | undefined)[]) => dates.filter((value): value is string => !!value).sort().pop() ?? null;

function withTotals(order: OrderDetail): OrderDetail {
  return {
    ...order,
    expectedDate: latest(order.items.map((item) => item.expectedDate)),
    itemCount: order.items.length,
    amount: order.items.reduce((sum, item) => sum + item.ordered * (item.price ?? 0), 0),
  };
}

const toSummary = ({ items: _items, ...summary }: OrderDetail): OrderSummary => summary;

function findOrder(id: number) {
  const order = orders.find((entry) => entry.id === id);
  if (!order) throw new Error('발주를 찾을 수 없어요.');
  return order;
}

export const ordersMock = {
  list: (period?: OrderPeriod) => {
    if (period?.from && period.to && period.from > period.to) throw new Error('조회 시작일(from)이 종료일(to)보다 늦습니다.');
    return orders.filter((order) => inPeriod(order, period)).map((order) => toSummary(withTotals(order)));
  },
  /** 이번 달 집계 (서버 GET /orders/summary 와 같은 계산) */
  summary: (empty: boolean): OrderMonthSummary => {
    const today = day(0);
    const month = today.slice(0, 7);
    const [year, monthNumber] = month.split('-').map(Number);
    const endDate = `${month}-${String(new Date(year, monthNumber, 0).getDate()).padStart(2, '0')}`;
    const monthly = empty ? [] : orders.filter((order) => orderDate(order).startsWith(month)).map(withTotals);
    return {
      month, startDate: `${month}-01`, endDate,
      orderCount: monthly.length,
      totalAmount: monthly.reduce((sum, order) => sum + (order.amount ?? 0), 0),
      pendingCount: monthly.filter((order) => order.status === 'ordered').length,
    };
  },
  get: (id: number) => withTotals(findOrder(id)),
  /** 전량 입고: 발주 수량 그대로 받은 걸로 처리 (MVP는 부분 입고 없음) */
  receive: (id: number) => {
    const order = findOrder(id);
    if (order.status === 'received') throw new Error('이미 입고 완료된 발주예요.');
    order.items = order.items.map((item) => {
      const quantity = item.ordered;
      inventoryMock.add(item.name, quantity);
      return { ...item, received: quantity };
    });
    order.status = 'received';
    return withTotals(order);
  },
};
