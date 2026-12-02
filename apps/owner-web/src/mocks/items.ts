import type { Item, ItemInput } from '../types';

/** 카페 재료. 원두·파우더는 g, 우유·시럽은 ml, 컵·뚜껑은 개 단위 */
const items: Item[] = [
  { id: 1, name: '원두 (하우스 블렌드)', category: '원두', unit: 'g', packSize: 1000, unitPrice: 28000, safetyStock: 3000, leadTimeDays: 2, supplier: '빈스로스터리' },
  { id: 2, name: '디카페인 원두', category: '원두', unit: 'g', packSize: 500, unitPrice: 17000, safetyStock: 1000, leadTimeDays: 3, supplier: '빈스로스터리' },
  { id: 3, name: '우유', category: '유제품', unit: 'ml', packSize: 1000, unitPrice: 2900, safetyStock: 10000, leadTimeDays: 1, supplier: '서울우유대리점' },
  { id: 4, name: '오트밀크', category: '유제품', unit: 'ml', packSize: 1000, unitPrice: 2900, safetyStock: 3000, leadTimeDays: 2, supplier: '서울우유대리점' },
  { id: 5, name: '휘핑크림', category: '유제품', unit: 'ml', packSize: 500, unitPrice: 4500, safetyStock: 1000, leadTimeDays: 1, supplier: '서울우유대리점' },
  { id: 6, name: '바닐라 시럽', category: '시럽·소스', unit: 'ml', packSize: 1000, unitPrice: 12000, safetyStock: 500, leadTimeDays: 3, supplier: '카페유통' },
  { id: 7, name: '초코 소스', category: '시럽·소스', unit: 'g', packSize: 1900, unitPrice: 15000, safetyStock: 600, leadTimeDays: 3, supplier: '카페유통' },
  { id: 8, name: '연유', category: '시럽·소스', unit: 'g', packSize: 500, unitPrice: 4000, safetyStock: 300, leadTimeDays: 3, supplier: '카페유통' },
  { id: 9, name: '녹차 파우더', category: '파우더', unit: 'g', packSize: 500, unitPrice: 17000, safetyStock: 300, leadTimeDays: 3, supplier: '카페유통' },
  { id: 10, name: '아이스컵 16oz', category: '포장재', unit: '개', packSize: 1000, unitPrice: 70000, safetyStock: 300, leadTimeDays: 2, supplier: '패키지몰' },
  { id: 11, name: '핫컵 12oz', category: '포장재', unit: '개', packSize: 1000, unitPrice: 70000, safetyStock: 300, leadTimeDays: 2, supplier: '패키지몰' },
  { id: 12, name: '컵 뚜껑', category: '포장재', unit: '개', packSize: 1000, unitPrice: 70000, safetyStock: 500, leadTimeDays: 2, supplier: '패키지몰' },
  { id: 13, name: '빨대', category: '포장재', unit: '개', packSize: 500, unitPrice: 9000, safetyStock: 300, leadTimeDays: 2, supplier: '패키지몰' },
  { id: 14, name: '크루아상', category: '베이커리', unit: '개', packSize: 20, unitPrice: 28000, safetyStock: 10, leadTimeDays: 1, supplier: '브레드팩토리' },
  { id: 15, name: '치즈케이크', category: '베이커리', unit: '조각', packSize: 12, unitPrice: 34800, safetyStock: 6, leadTimeDays: 1, supplier: '브레드팩토리' },
];

/** 품목 추가 화면에서 고르는 목록 */
export const ITEM_CATEGORIES = ['원두', '유제품', '시럽·소스', '파우더', '포장재', '베이커리', '기타'];
export const ITEM_UNITS = ['g', 'ml', '개', '조각', 'kg', 'L'];
export const SUPPLIERS = ['빈스로스터리', '서울우유대리점', '카페유통', '패키지몰', '브레드팩토리'];

export const itemsMock = {
  list: () => items,
  find: (id: number) => items.find((item) => item.id === id),
  create: (input: ItemInput) => {
    const item = { id: Math.max(0, ...items.map((entry) => entry.id)) + 1, ...input };
    items.push(item);
    return item;
  },
  update: (id: number, input: ItemInput) => {
    const target = items.find((item) => item.id === id);
    if (!target) throw new Error('없는 품목이에요.');
    Object.assign(target, input);
    return target;
  },
  remove: (id: number) => {
    const index = items.findIndex((item) => item.id === id);
    if (index >= 0) items.splice(index, 1);
  },
  options: () => ({ categories: ITEM_CATEGORIES, units: ITEM_UNITS, suppliers: SUPPLIERS }),
};
