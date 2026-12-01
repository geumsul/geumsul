import type { InventoryChange, InventoryItem } from '../types';
import { at } from './time';

const inventory: InventoryItem[] = [
  { itemId: 1, name: '양파', detail: '국내산 · 중', stock: 7.5, unit: 'kg', safetyStock: 5, updatedAt: at(0, 9, 12) },
  { itemId: 2, name: '대파', detail: '국내산 · 1단', stock: 2, unit: '단', safetyStock: 5, updatedAt: at(0, 9, 10) },
  { itemId: 3, name: '돼지고기 앞다리살', detail: '냉장 · 국내산', stock: 12.5, unit: 'kg', safetyStock: 8, updatedAt: at(0, 8, 55) },
  { itemId: 4, name: '두부', detail: '찌개용 · 300g', stock: 8, unit: '개', safetyStock: 10, updatedAt: at(-1, 22, 30) },
  { itemId: 5, name: '계란', detail: '대란 · 30구', stock: 1, unit: '판', safetyStock: 3, updatedAt: at(-1, 22, 28) },
  { itemId: 6, name: '고춧가루', detail: '국내산 · 보통맛', stock: 3.2, unit: 'kg', safetyStock: 2, updatedAt: at(-1, 18, 10) },
  { itemId: 7, name: '쌀', detail: '신동진 · 20kg', stock: 4, unit: '포대', safetyStock: 2, updatedAt: at(-2, 20, 0) },
  { itemId: 8, name: '참기름', detail: '국산 · 350ml', stock: 6, unit: '병', safetyStock: 4, updatedAt: at(-2, 20, 0) },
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
};
