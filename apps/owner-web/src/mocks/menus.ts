import type { Menu, MenuInput } from '../types';
import { itemsMock } from './items';

type StoredMenu = Omit<Menu, 'recipe'> & { recipe: { itemId: number; quantity: number }[] };

// 재료 id (mocks/items.ts 참고)
const BEAN = 1, DECAF = 2, MILK = 3, OAT = 4, WHIP = 5, VANILLA = 6, CHOCO = 7, CONDENSED = 8, MATCHA = 9;
const ICE_CUP = 10, HOT_CUP = 11, LID = 12, STRAW = 13, CROISSANT = 14, CHEESECAKE = 15;

/** 아이스 음료 포장 (컵 + 뚜껑 + 빨대), 따뜻한 음료 포장 (컵 + 뚜껑) */
const ice = [{ itemId: ICE_CUP, quantity: 1 }, { itemId: LID, quantity: 1 }, { itemId: STRAW, quantity: 1 }];
const hot = [{ itemId: HOT_CUP, quantity: 1 }, { itemId: LID, quantity: 1 }];

/** 카페 메뉴 + 한 잔당 재료 사용량. 분류는 데모 시드(아티제 소분류)처럼 음료 · 베이커리 · 디저트 (#102) */
const menus: StoredMenu[] = [
  { id: 1, name: '아메리카노', category: '음료', price: 4000, recipe: [{ itemId: BEAN, quantity: 18 }, ...hot] },
  { id: 2, name: '아이스 아메리카노', category: '음료', price: 4500, recipe: [{ itemId: BEAN, quantity: 18 }, ...ice] },
  { id: 3, name: '카페라떼', category: '음료', price: 5000, recipe: [{ itemId: BEAN, quantity: 18 }, { itemId: MILK, quantity: 200 }, ...hot] },
  { id: 4, name: '바닐라라떼', category: '음료', price: 5500, recipe: [{ itemId: BEAN, quantity: 18 }, { itemId: MILK, quantity: 200 }, { itemId: VANILLA, quantity: 20 }, ...hot] },
  { id: 5, name: '연유라떼', category: '음료', price: 5800, recipe: [{ itemId: BEAN, quantity: 18 }, { itemId: MILK, quantity: 180 }, { itemId: CONDENSED, quantity: 25 }, ...ice] },
  { id: 6, name: '오트라떼', category: '음료', price: 5800, recipe: [{ itemId: BEAN, quantity: 18 }, { itemId: OAT, quantity: 200 }, ...hot] },
  { id: 7, name: '디카페인 아메리카노', category: '음료', price: 4500, recipe: [{ itemId: DECAF, quantity: 18 }, ...hot] },
  { id: 8, name: '카페모카', category: '음료', price: 5800, recipe: [{ itemId: BEAN, quantity: 18 }, { itemId: MILK, quantity: 180 }, { itemId: CHOCO, quantity: 30 }, { itemId: WHIP, quantity: 20 }, ...hot] },
  { id: 9, name: '녹차라떼', category: '음료', price: 5500, recipe: [{ itemId: MATCHA, quantity: 15 }, { itemId: MILK, quantity: 220 }, ...hot] },
  { id: 10, name: '초코라떼', category: '음료', price: 5500, recipe: [{ itemId: CHOCO, quantity: 35 }, { itemId: MILK, quantity: 220 }, { itemId: WHIP, quantity: 20 }, ...hot] },
  { id: 11, name: '크루아상', category: '베이커리', price: 3800, recipe: [{ itemId: CROISSANT, quantity: 1 }] },
  { id: 12, name: '치즈케이크', category: '디저트', price: 6500, recipe: [{ itemId: CHEESECAKE, quantity: 1 }] },
];

/** 재료 id에 이름, 단위 붙여서 화면용으로 바꿈 */
function toMenu(menu: StoredMenu): Menu {
  return {
    ...menu,
    recipe: menu.recipe.map((line) => {
      const item = itemsMock.find(line.itemId);
      return { itemId: line.itemId, itemName: item?.name ?? '(삭제된 재료)', unit: item?.unit ?? '', quantity: line.quantity };
    }),
  };
}

export const menusMock = {
  list: () => menus.map(toMenu),
  names: () => menus.map((menu) => menu.name),
  create: (input: MenuInput) => {
    if (menus.some((menu) => menu.name === input.name)) throw new Error('같은 이름의 메뉴가 이미 있어요.');
    const menu: StoredMenu = { id: Math.max(0, ...menus.map((entry) => entry.id)) + 1, ...input };
    menus.push(menu);
    return toMenu(menu);
  },
  update: (id: number, input: MenuInput) => {
    const index = menus.findIndex((menu) => menu.id === id);
    if (index < 0) throw new Error('메뉴를 찾을 수 없어요.');
    if (menus.some((menu) => menu.name === input.name && menu.id !== id)) throw new Error('같은 이름의 메뉴가 이미 있어요.');
    menus[index] = { id, ...input };
    return toMenu(menus[index]);
  },
  remove: (id: number) => {
    const index = menus.findIndex((menu) => menu.id === id);
    if (index < 0) throw new Error('메뉴를 찾을 수 없어요.');
    menus.splice(index, 1);
  },
};
