import type { Supplier, SupplierInput } from '../types';

/** mock 거래처. 품목은 supplierId로 여기를 가리킴 (mocks/items.ts) */
const suppliers: Supplier[] = [
  { id: 1, name: '빈스로스터리', contactInfo: '010-2345-6789', orderDeadline: '14:00', minOrderQuantity: 1 },
  { id: 2, name: '서울우유대리점', contactInfo: '02-333-4444', orderDeadline: '16:00', minOrderQuantity: 5 },
  { id: 3, name: '카페유통', contactInfo: '031-555-1212', orderDeadline: '15:00', minOrderQuantity: 1 },
  { id: 4, name: '패키지몰', contactInfo: null, orderDeadline: '12:00', minOrderQuantity: 1 },
  { id: 5, name: '브레드팩토리', contactInfo: '010-9876-5432', orderDeadline: null, minOrderQuantity: 1 },
];

/** 거래처를 지우면 그 거래처 쓰던 품목은 미지정으로 바꿔야 해서 items 쪽에서 연결함 */
let onRemove: (id: number) => void = () => {};

export const suppliersMock = {
  list: () => suppliers,
  find: (id: number | null) => (id === null ? undefined : suppliers.find((supplier) => supplier.id === id)),
  create: (input: SupplierInput) => {
    const supplier = { id: Math.max(0, ...suppliers.map((entry) => entry.id)) + 1, ...input };
    suppliers.push(supplier);
    return supplier;
  },
  update: (id: number, input: SupplierInput) => {
    const target = suppliers.find((supplier) => supplier.id === id);
    if (!target) throw new Error('거래처를 찾을 수 없어요.');
    Object.assign(target, input);
    return target;
  },
  remove: (id: number) => {
    const index = suppliers.findIndex((supplier) => supplier.id === id);
    if (index < 0) throw new Error('거래처를 찾을 수 없어요.');
    suppliers.splice(index, 1);
    onRemove(id);
    return { message: '거래처가 삭제되었습니다.' };
  },
  onRemove: (handler: (id: number) => void) => { onRemove = handler; },
};
