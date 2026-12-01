import type { OrderDetail, OrderSummary, ReceiveInput } from '../types';
import { at, day } from './time';
import { inventoryMock } from './inventory';

const orders: OrderDetail[] = [
  {
    id: 103, orderedAt: at(0, 9, 24), supplier: '빈스로스터리', expectedDate: day(1), status: 'ordered', itemCount: 0, amount: 0,
    items: [
      { id: 1, name: '원두 (하우스 블렌드)', detail: '1봉 = 1,000g', ordered: 5000, received: 0, unit: 'g', price: 28 },
      { id: 2, name: '디카페인 원두', detail: '1봉 = 500g', ordered: 1000, received: 0, unit: 'g', price: 34 },
    ],
  },
  {
    id: 102, orderedAt: at(0, 9, 24), supplier: '서울우유대리점', expectedDate: day(1), status: 'ordered', itemCount: 0, amount: 0,
    items: [
      { id: 3, name: '우유', detail: '1팩 = 1,000ml', ordered: 9000, received: 0, unit: 'ml', price: 3 },
      { id: 4, name: '휘핑크림', detail: '1팩 = 500ml', ordered: 1000, received: 0, unit: 'ml', price: 9 },
    ],
  },
  {
    id: 101, orderedAt: at(-1, 10, 12), supplier: '패키지몰', expectedDate: day(0), status: 'received', itemCount: 0, amount: 0,
    items: [{ id: 5, name: '핫컵 12oz', detail: '1박스 = 1,000개', ordered: 1000, received: 1000, unit: '개', price: 70 }],
  },
  {
    id: 100, orderedAt: at(-1, 10, 12), supplier: '브레드팩토리', expectedDate: day(0), status: 'received', itemCount: 0, amount: 0,
    items: [{ id: 6, name: '크루아상', detail: '1박스 = 20개', ordered: 20, received: 20, unit: '개', price: 1400 }],
  },
];

function withTotals(order: OrderDetail): OrderDetail {
  return {
    ...order,
    itemCount: order.items.length,
    amount: order.items.reduce((sum, item) => sum + item.ordered * item.price, 0),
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
  /** 입고 확인: 받은 수량 기록하고 바로 입고 완료 (MVP는 부분 입고 없음) */
  receive: (id: number, input: ReceiveInput) => {
    const order = findOrder(id);
    if (order.status === 'received') throw new Error('이미 입고 완료된 발주예요.');
    order.items = order.items.map((item) => {
      const quantity = input.items.find((entry) => entry.orderItemId === item.id)?.quantity ?? item.ordered;
      inventoryMock.add(item.name, quantity);
      return { ...item, received: quantity };
    });
    order.status = 'received';
    return withTotals(order);
  },
};
