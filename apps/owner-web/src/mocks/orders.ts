import type { OrderDetail, OrderItem, OrderStatus, OrderSummary, ReceiveInput } from '../types';
import { at, day } from './time';

const orders: OrderDetail[] = [
  {
    id: 103, orderedAt: at(0, 9, 24), supplier: '신선유통', expectedDate: day(1), status: 'ordered', itemCount: 0, amount: 0,
    items: [
      { id: 1, name: '양파', detail: '국내산 · 중', ordered: 10, received: 0, unit: 'kg', price: 2800 },
      { id: 2, name: '대파', detail: '국내산 · 1단', ordered: 6, received: 0, unit: '단', price: 3200 },
    ],
  },
  {
    id: 102, orderedAt: at(0, 9, 24), supplier: '우리축산', expectedDate: day(1), status: 'partial', itemCount: 0, amount: 0,
    items: [{ id: 3, name: '돼지고기 앞다리살', detail: '냉장 · 국내산', ordered: 15, received: 10, unit: 'kg', price: 8900 }],
  },
  {
    id: 101, orderedAt: at(-1, 10, 12), supplier: '한결식품', expectedDate: day(0), status: 'received', itemCount: 0, amount: 0,
    items: [
      { id: 4, name: '두부', detail: '찌개용 · 300g', ordered: 20, received: 20, unit: '개', price: 1100 },
      { id: 5, name: '고춧가루', detail: '국내산 · 보통맛', ordered: 3, received: 3, unit: 'kg', price: 14500 },
    ],
  },
  {
    id: 100, orderedAt: at(-1, 10, 12), supplier: '바른계란', expectedDate: day(0), status: 'received', itemCount: 0, amount: 0,
    items: [{ id: 6, name: '계란', detail: '대란 · 30구', ordered: 4, received: 4, unit: '판', price: 7200 }],
  },
];

const statusOf = (items: OrderItem[]): OrderStatus =>
  items.every((item) => item.received >= item.ordered) ? 'received' : items.some((item) => item.received > 0) ? 'partial' : 'ordered';

function withTotals(order: OrderDetail): OrderDetail {
  return {
    ...order,
    itemCount: order.items.length,
    amount: order.items.reduce((sum, item) => sum + item.ordered * item.price, 0),
    status: statusOf(order.items),
  };
}

const toSummary = ({ items: _items, ...summary }: OrderDetail): OrderSummary => summary;

function findOrder(id: number) {
  const order = orders.find((entry) => entry.id === id);
  if (!order) throw new Error('발주를 찾을 수 없어요.');
  return order;
}

export const ordersMock = {
  list: () => orders.map((order) => toSummary(withTotals(order))),
  get: (id: number) => withTotals(findOrder(id)),
  receive: (id: number, input: ReceiveInput) => {
    const order = findOrder(id);
    order.items = order.items.map((item) => {
      const incoming = input.items.find((entry) => entry.orderItemId === item.id)?.quantity ?? 0;
      return { ...item, received: Math.min(item.ordered, item.received + incoming) };
    });
    return withTotals(order);
  },
};
