import type { MenuAlias, MenuSuggestion } from '../types';
import { menusMock } from './menus';

/** POS 메뉴 이름(별칭) mock (#174). 서버처럼 앞뒤 공백·대소문자 무시로 비교 */
const keyOf = (name: string) => name.trim().toLowerCase();
const compact = (name: string) => keyOf(name).replace(/\s+/g, '');

let aliases: MenuAlias[] = [
  { id: 1, alias: '아아', menuId: menusMock.list()[0]?.id ?? 1, menuName: menusMock.list()[0]?.name ?? '아메리카노', createdAt: new Date().toISOString() },
];

/** 서버 difflib 대신 간단히: 한쪽이 다른 쪽을 포함하거나 같은 글자가 절반 이상 */
function similarity(a: string, b: string): number {
  const [x, y] = [compact(a), compact(b)];
  if (!x || !y) return 0;
  if (x.includes(y) || y.includes(x)) return 0.8;
  const shared = [...new Set(x)].filter((char) => y.includes(char)).length;
  return shared / Math.max(new Set(x).size, new Set(y).size);
}

export const menuAliasesMock = {
  list: (menuId?: number) => aliases.filter((alias) => menuId === undefined || alias.menuId === menuId),
  /** 업로드 매칭용: 별칭 → 메뉴 이름 (판매 중인 메뉴만) */
  resolve: (name: string): string | null => {
    const found = aliases.find((alias) => keyOf(alias.alias) === keyOf(name));
    return found && menusMock.names().includes(found.menuName) ? found.menuName : null;
  },
  save: (items: { alias: string; menuId: number }[]) => {
    const menus = menusMock.list();
    return items.map(({ alias, menuId }) => {
      const menu = menus.find((entry) => entry.id === menuId);
      if (!menu) throw new Error('메뉴를 찾을 수 없습니다.');
      if (menus.some((entry) => entry.name === alias.trim())) throw new Error(`'${alias.trim()}'은(는) 이미 메뉴 이름이라 별칭으로 저장할 필요가 없습니다.`);
      const saved: MenuAlias = { id: Math.max(0, ...aliases.map((entry) => entry.id)) + 1, alias: alias.trim(), menuId, menuName: menu.name, createdAt: new Date().toISOString() };
      aliases = [...aliases.filter((entry) => keyOf(entry.alias) !== keyOf(alias)), saved];
      return saved;
    });
  },
  remove: (id: number) => {
    if (!aliases.some((alias) => alias.id === id)) throw new Error('별칭을 찾을 수 없습니다.');
    aliases = aliases.filter((alias) => alias.id !== id);
  },
  /** mock은 Gemini 없이: 라떼가 들어간 이름은 'AI 추천' 흉내, 나머지는 유사도 */
  suggest: (names: string[]): MenuSuggestion[] => {
    const menus = menusMock.list();
    return names.map((name) => {
      const latte = /라떼|latte/i.test(name) ? menus.find((menu) => /라떼/.test(menu.name)) : undefined;
      if (latte) return { name, menuId: latte.id, menuName: latte.name, reason: '라떼 종류라서 같은 메뉴로 볼 수 있어요.', method: 'ai' };
      const best = menus.map((menu) => ({ menu, score: similarity(name, menu.name) })).sort((a, b) => b.score - a.score)[0];
      return best && best.score >= 0.4
        ? { name, menuId: best.menu.id, menuName: best.menu.name, reason: `메뉴 '${best.menu.name}'와(과) 이름이 비슷해요 (유사도 ${Math.round(best.score * 100)}%)`, method: 'similarity' }
        : { name, menuId: null, menuName: null, reason: '비슷한 메뉴 이름을 찾지 못했어요. 직접 골라주세요.', method: 'similarity' };
    });
  },
};
