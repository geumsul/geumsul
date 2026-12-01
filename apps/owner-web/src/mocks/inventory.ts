import type { InventoryChange, InventoryItem } from '../types';
import { at, isWarmSeason } from './time';

// 더운 철엔 아이스컵, 추운 철엔 핫컵이 빨리 줄어듦
const warm = isWarmSeason();

const inventory: InventoryItem[] = [
  { itemId: 1, name: '원두 (하우스 블렌드)', detail: '브라질·콜롬비아 블렌드', stock: 2400, unit: 'g', safetyStock: 3000, updatedAt: at(0, 9, 12) },
  { itemId: 2, name: '디카페인 원두', detail: '콜롬비아', stock: 1500, unit: 'g', safetyStock: 1000, updatedAt: at(0, 9, 10) },
  { itemId: 3, name: '우유', detail: '1L 팩 · 유통기한 짧음', stock: 8000, unit: 'ml', safetyStock: 10000, updatedAt: at(0, 8, 55) },
  { itemId: 4, name: '오트밀크', detail: '1L 팩', stock: 5000, unit: 'ml', safetyStock: 3000, updatedAt: at(-1, 22, 30) },
  { itemId: 5, name: '휘핑크림', detail: '500ml 팩 · 유통기한 짧음', stock: 1500, unit: 'ml', safetyStock: 1000, updatedAt: at(-1, 22, 28) },
  { itemId: 6, name: '바닐라 시럽', detail: '1L 병', stock: 700, unit: 'ml', safetyStock: 500, updatedAt: at(-1, 18, 10) },
  { itemId: 7, name: '초코 소스', detail: '1.9kg 병', stock: 1200, unit: 'g', safetyStock: 600, updatedAt: at(-2, 20, 0) },
  { itemId: 8, name: '연유', detail: '500g 통', stock: 420, unit: 'g', safetyStock: 300, updatedAt: at(-2, 20, 0) },
  { itemId: 9, name: '녹차 파우더', detail: '500g 봉', stock: 380, unit: 'g', safetyStock: 300, updatedAt: at(-2, 20, 0) },
  { itemId: 10, name: '아이스컵 16oz', detail: 'PET', stock: warm ? 180 : 520, unit: '개', safetyStock: 300, updatedAt: at(-1, 21, 0) },
  { itemId: 11, name: '핫컵 12oz', detail: '종이컵', stock: warm ? 520 : 180, unit: '개', safetyStock: 300, updatedAt: at(-1, 21, 0) },
  { itemId: 12, name: '컵 뚜껑', detail: '핫·아이스 공용', stock: 900, unit: '개', safetyStock: 500, updatedAt: at(-1, 21, 0) },
  { itemId: 13, name: '빨대', detail: '종이 빨대', stock: 640, unit: '개', safetyStock: 300, updatedAt: at(-1, 21, 0) },
  { itemId: 14, name: '크루아상', detail: '냉동 생지 · 당일 소진', stock: 12, unit: '개', safetyStock: 10, updatedAt: at(0, 7, 40) },
  { itemId: 15, name: '치즈케이크', detail: '홀케이크 1판 = 12조각 · 냉장 3일', stock: 4, unit: '조각', safetyStock: 6, updatedAt: at(0, 7, 40) },
];

export const inventoryMock = {
  list: () => inventory,
  change: ({ itemId, mode, quantity }: InventoryChange) => {
    const target = inventory.find((entry) => entry.itemId === itemId);
    if (!target) throw new Error('없는 품목이에요.');
    target.stock = mode === 'dispose' ? Math.max(0, target.stock - quantity) : quantity;
    target.updatedAt = new Date().toISOString();
    return target;
  },
  /** 입고되면 재고 늘림 */
  add: (name: string, quantity: number) => {
    const target = inventory.find((entry) => entry.name === name);
    if (target) {
      target.stock += quantity;
      target.updatedAt = new Date().toISOString();
    }
  },
};
