import type { DraftDetail, DraftItem, DraftStatus, DraftSummary } from '../types';
import { at, day } from './time';

/** 오늘 초안 품목 */
const todayItems: DraftItem[] = [
  { id: 1, name: '양파', detail: '국내산 · 중', stock: 3.2, demand: 11.8, recommended: 10, final: 10, unit: 'kg', supplier: '신선유통', price: 2800, factors: [{ label: '요일 효과', value: 15, detail: '평소 이 요일 사용량이 높아요' }, { label: '비 예보 영향', value: -8, detail: '방문 고객이 다소 줄 수 있어요' }, { label: '최근 7일 사용 추세', value: 5, detail: '평균보다 사용량이 늘었어요' }] },
  { id: 2, name: '대파', detail: '국내산 · 1단', stock: 2, demand: 7.4, recommended: 6, final: 6, unit: '단', supplier: '신선유통', price: 3200, factors: [{ label: '안전재고 보충', value: 22, detail: '현재 재고가 안전재고보다 적어요' }, { label: '요일 효과', value: 12, detail: '이 요일 평균 판매량을 반영했어요' }, { label: '최근 7일 사용 추세', value: 3, detail: '완만하게 사용량이 늘고 있어요' }] },
  { id: 3, name: '돼지고기 앞다리살', detail: '냉장 · 국내산', stock: 4.5, demand: 18.2, recommended: 15, final: 15, unit: 'kg', supplier: '우리축산', price: 8900, factors: [{ label: '요일 효과', value: 18, detail: '제육볶음 주문이 이 요일에 많아요' }, { label: '날씨 영향', value: -4, detail: '비 예보를 소폭 반영했어요' }] },
  { id: 4, name: '두부', detail: '찌개용 · 300g', stock: 8, demand: 25, recommended: 20, final: 20, unit: '개', supplier: '한결식품', price: 1100, factors: [{ label: '최근 7일 평균 대비', value: 5, detail: '찌개류 주문이 증가했어요' }, { label: '요일 효과', value: 11, detail: '이 요일 평균 판매량을 반영했어요' }, { label: '현재 재고 반영', value: -6, detail: '남은 재고 8개를 차감했어요' }] },
  { id: 5, name: '계란', detail: '대란 · 30구', stock: 1, demand: 5.2, recommended: 4, final: 4, unit: '판', supplier: '바른계란', price: 7200, factors: [{ label: '안전재고 보충', value: 20, detail: '현재 재고가 1판뿐이에요' }, { label: '최근 7일 평균 대비', value: 7, detail: '계란 메뉴 판매가 늘었어요' }, { label: '날씨 영향', value: -3, detail: '날씨 영향을 소폭 반영했어요' }] },
  { id: 6, name: '쌀', detail: '신동진 · 20kg', stock: 2, demand: 2.8, recommended: 2, final: 2, unit: '포대', supplier: '좋은쌀상회', price: 54000, factors: [{ label: '요일 효과', value: 14, detail: '이 요일 식사 주문량이 높아요' }, { label: '최근 7일 평균 대비', value: 2, detail: '평균과 비슷한 수준이에요' }] },
];

/** 지난 초안은 오늘 품목 중 일부로 만듦 */
const pastItems = (count: number, scale: number): DraftItem[] =>
  todayItems.slice(0, count).map((item) => {
    const qty = Math.max(1, Math.round(item.recommended * scale));
    return { ...item, recommended: qty, final: qty };
  });

const drafts: DraftDetail[] = [
  { id: 5, targetDate: day(1), createdAt: at(0, 6, 0), status: 'pending', items: todayItems, itemCount: 0, amount: 0 },
  { id: 4, targetDate: day(0), createdAt: at(-1, 6, 0), status: 'approved', items: pastItems(5, 0.9), itemCount: 0, amount: 0 },
  { id: 3, targetDate: day(-1), createdAt: at(-2, 6, 0), status: 'approved', items: pastItems(6, 1.1), itemCount: 0, amount: 0 },
  { id: 2, targetDate: day(-2), createdAt: at(-3, 6, 0), status: 'rejected', items: pastItems(4, 0.8), itemCount: 0, amount: 0 },
  { id: 1, targetDate: day(-3), createdAt: at(-4, 6, 0), status: 'expired', items: pastItems(5, 1), itemCount: 0, amount: 0 },
];

/** 품목 수, 금액은 품목에서 계산 (목록이랑 상세 숫자 맞추려고) */
function withTotals(draft: DraftDetail): DraftDetail {
  return {
    ...draft,
    itemCount: draft.items.length,
    amount: draft.items.reduce((sum, item) => sum + item.final * item.price, 0),
  };
}

const toSummary = ({ items: _items, ...summary }: DraftDetail): DraftSummary => summary;

function findDraft(id: number) {
  const draft = drafts.find((entry) => entry.id === id);
  if (!draft) throw new Error('초안을 찾을 수 없어요.');
  return draft;
}

export const draftsMock = {
  list: () => drafts.map((draft) => toSummary(withTotals(draft))),
  get: (id: number) => withTotals(findDraft(id)),
  updateItem: (draftId: number, itemId: number, final: number) => {
    const draft = findDraft(draftId);
    draft.items = draft.items.map((item) => (item.id === itemId ? { ...item, final } : item));
    return withTotals(draft);
  },
  setStatus: (id: number, status: DraftStatus) => {
    const draft = findDraft(id);
    draft.status = status;
    return withTotals(draft);
  },
};
