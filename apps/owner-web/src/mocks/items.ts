import type { Item, ItemInput } from '../types';

const items: Item[] = [
  { id: 1, name: '양파', category: '채소', unit: 'kg', bundle: '1망 = 10kg', safetyStock: 5, leadTimeDays: 1, supplier: '신선유통' },
  { id: 2, name: '대파', category: '채소', unit: '단', bundle: '1박스 = 10단', safetyStock: 5, leadTimeDays: 1, supplier: '신선유통' },
  { id: 3, name: '돼지고기 앞다리살', category: '육류', unit: 'kg', bundle: '1박스 = 10kg', safetyStock: 8, leadTimeDays: 2, supplier: '우리축산' },
  { id: 4, name: '두부', category: '가공식품', unit: '개', bundle: '1박스 = 20개', safetyStock: 10, leadTimeDays: 1, supplier: '한결식품' },
  { id: 5, name: '계란', category: '유제품·난류', unit: '판', bundle: '1박스 = 6판', safetyStock: 3, leadTimeDays: 1, supplier: '바른계란' },
  { id: 6, name: '고춧가루', category: '양념·소스', unit: 'kg', bundle: '1봉 = 1kg', safetyStock: 2, leadTimeDays: 3, supplier: '한결식품' },
  { id: 7, name: '쌀', category: '곡류', unit: '포대', bundle: '1포대 = 20kg', safetyStock: 2, leadTimeDays: 2, supplier: '좋은쌀상회' },
  { id: 8, name: '참기름', category: '양념·소스', unit: '병', bundle: '1박스 = 12병', safetyStock: 4, leadTimeDays: 2, supplier: '한결식품' },
];

/** 품목 추가 화면에서 고르는 목록 */
export const ITEM_CATEGORIES = ['채소', '육류', '수산물', '곡류', '유제품·난류', '가공식품', '양념·소스', '기타'];
export const ITEM_UNITS = ['kg', '개', '박스', '단', '판', '병', '포대'];
export const SUPPLIERS = ['신선유통', '우리축산', '한결식품', '바른계란', '좋은쌀상회'];

export const itemsMock = {
  list: () => items,
  create: (input: ItemInput) => {
    const item = { id: Math.max(0, ...items.map((entry) => entry.id)) + 1, ...input };
    items.push(item);
    return item;
  },
  options: () => ({ categories: ITEM_CATEGORIES, units: ITEM_UNITS, suppliers: SUPPLIERS }),
};
