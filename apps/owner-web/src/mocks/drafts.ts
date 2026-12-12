import type { DraftDetail, DraftFactor, DraftGenerateResult, DraftItem, DraftStatus, DraftSummary } from '../types';
import { at, day, isTomorrowWeekend, isWarmSeason, tomorrowWeekday } from './time';
import { itemsMock } from './items';
import { storeEventsMock } from './storeEvents';

/**
 * 내일 요일에 맞는 근거 문구 (주말인데 평일 문구 나오면 이상하니까)
 * 근거는 모델이 실제로 쓰는 것만 (판매 추세·요일·메뉴별 예측, 안전재고, 현재 재고, #126). 날씨·상권 언급 X
 */
const weekend = isTomorrowWeekend();
const warm = isWarmSeason();
const dayFactor = (value: number, what: string): DraftFactor => weekend
  ? { label: '주말 효과', value, detail: `주말엔 평일보다 ${what} 판매가 많아요` }
  : { label: '요일 패턴', value: Math.round(value / 2), detail: `${tomorrowWeekday()} 평균 ${what} 판매량을 반영했어요` };

const cup = warm
  ? { name: '아이스컵 16oz', productId: 10, factor: { label: '아이스 음료 판매 예측', value: 15, detail: '아이스 음료 예측 판매량만큼 컵이 필요해요' } }
  : { name: '핫컵 12oz', productId: 11, factor: { label: '따뜻한 음료 판매 예측', value: 14, detail: '따뜻한 음료 예측 판매량만큼 컵이 필요해요' } };

/** 오늘 초안 품목 (카페). 가격은 기본 단위(g, ml, 개)당 원 */
const todayItems: DraftItem[] = [
  { id: 1, productId: 1, name: '원두 (하우스 블렌드)', detail: '1봉 = 1,000g', stock: 2400, demand: 4300, recommended: 5000, final: 5000, unit: 'g', supplier: '빈스로스터리', price: 28, factors: [dayFactor(18, '커피'), { label: '판매 추세', value: 6, detail: '아메리카노 판매가 늘고 있어요' }, { label: '현재 재고 반영', value: -10, detail: '남은 원두 2,400g을 차감했어요' }] },
  { id: 2, productId: 3, name: '우유', detail: '1팩 = 1,000ml', stock: 8000, demand: 14500, recommended: 9000, final: 9000, unit: 'ml', supplier: '서울우유대리점', price: 3, adjustmentReset: true, previousAdjusted: 6000, factors: [{ label: '안전재고 보충', value: 20, detail: '현재 재고가 안전재고보다 적어요' }, { label: '라떼류 판매 추세', value: 8, detail: '카페라떼, 바닐라라떼 주문이 늘었어요' }, { label: '유통기한 고려', value: -5, detail: '유통기한이 짧아 조금 적게 잡았어요' }] },
  { id: 3, productId: cup.productId, name: cup.name, detail: '1박스 = 1,000개', stock: 180, demand: 260, recommended: 1000, final: 1000, unit: '개', supplier: '패키지몰', price: warm ? 85 : 70, factors: [cup.factor, { label: '안전재고 보충', value: 12, detail: '현재 재고가 안전재고보다 적어요' }] },
  { id: 4, productId: 6, name: '바닐라 시럽', detail: '1병 = 1,000ml', stock: 700, demand: 420, recommended: 1000, final: 1000, unit: 'ml', supplier: '카페유통', price: 12, adjustmentReset: true, previousAdjusted: 1500, factors: [{ label: '리드타임 반영', value: 10, detail: '주문 후 3일 걸려서 미리 채워둬요' }, { label: '판매 추세', value: 3, detail: '바닐라라떼 판매가 꾸준해요' }] },
  { id: 5, productId: 15, name: '치즈케이크', detail: '1판 = 12조각', stock: 4, demand: 9, recommended: 12, final: 12, unit: '조각', supplier: '브레드팩토리', price: 2900, factors: [dayFactor(20, '디저트'), { label: '유통기한 고려', value: -8, detail: '냉장 3일이라 한 판만 잡았어요' }] },
  { id: 6, productId: 14, name: '크루아상', detail: '1박스 = 20개', stock: 12, demand: 18, recommended: 20, final: 20, unit: '개', supplier: '브레드팩토리', price: 1400, factors: [dayFactor(22, '오전 디저트'), { label: '유통기한 고려', value: -12, detail: '당일 소진해야 해서 넉넉히 잡지 않았어요' }] },
];

/**
 * 매장 일정 근거 (#142, 서버 #141 explanation 의 menu:* / event:* 와 같은 모양)
 * 원두: 예측 3,580g + 내일 단체 주문 음료 40잔(18g) = 720g, 치즈케이크: 예측 6조각 + 행사 1.5배 3조각
 */
const shortDay = (offset: number) => `${Number(day(offset).slice(5, 7))}/${Number(day(offset).slice(8, 10))}`;
todayItems[0].basis = { forecast: 3580, events: [{ type: 'GROUP_ORDER', label: `${shortDay(1)} 단체 주문 40개 (음료) 중 +40개 반영`, effect: 720, menuQty: 40, eventDate: day(1), category: '음료' }] };
todayItems[4].basis = { forecast: 6, events: [{ type: 'EVENT', label: `${shortDay(5)} 행사 1.5배 (디저트) +3개 반영`, effect: 3, menuQty: 3, eventDate: day(5), category: '디저트' }] };

/**
 * 콜드스타트 기준 (#171, 서버 #143 explanation.cold_start_basis 와 같은 모양)
 * 바닐라 시럽: 판매 5일 된 바닐라라떼 = 자기 평균 / 크루아상: 판매 없는 신메뉴 = '베이커리' 분류 2개 평균
 */
todayItems[3].coldStart = [{ menuId: 3, menuName: '바닐라라떼', method: 'OWN_AVERAGE', category: '커피', historyDays: 5, periodFrom: day(-5), periodTo: day(-1), salesDays: 5, menuCount: 1, dailyQty: 32 }];
todayItems[5].coldStart = [{ menuId: 9, menuName: '버터 크루아상', method: 'CATEGORY_AVERAGE', category: '베이커리', historyDays: 0, periodFrom: day(-14), periodTo: day(-1), salesDays: 14, menuCount: 2, dailyQty: 9 }];

/** 지난 초안은 오늘 품목 중 일부로 만듦 */
const pastItems = (count: number, scale: number): DraftItem[] =>
  todayItems.slice(0, count).map((item) => {
    const qty = Math.max(1, Math.round((item.recommended * scale) / 10) * 10);
    return { ...item, recommended: qty, final: qty, basis: undefined, coldStart: undefined };
  });

/** 초안에 쓴 예측 모델 (#119). 예전 초안(1·2번)은 모델 정보 없음 → "-" */
const LGBM = { name: 'menu_demand_lgbm_global', version: '2026.12.04', algorithm: 'lightgbm' };

const drafts: DraftDetail[] = [
  { id: 4, targetDate: day(1), createdAt: at(0, 6, 0), status: 'pending', items: todayItems, itemCount: 0, amount: 0, model: LGBM },
  { id: 3, targetDate: day(0), createdAt: at(-1, 6, 0), status: 'approved', items: pastItems(4, 0.9), itemCount: 0, amount: 0, model: LGBM },
  { id: 2, targetDate: day(-1), createdAt: at(-2, 6, 0), status: 'approved', items: pastItems(5, 1.1), itemCount: 0, amount: 0, model: null },
  { id: 1, targetDate: day(-2), createdAt: at(-3, 6, 0), status: 'rejected', items: pastItems(3, 0.8), itemCount: 0, amount: 0, model: null },
];

/**
 * 품목 수, 금액은 품목에서 계산 (목록이랑 상세 숫자 맞추려고)
 * 거래처 이름은 지금 품목 기준으로 다시 붙임 (서버도 초안 볼 때 품목 거래처를 조인해서 줌)
 */
function withTotals(draft: DraftDetail): DraftDetail {
  return {
    ...draft,
    items: draft.items.map((item) => ({ ...item, supplier: itemsMock.find(item.productId)?.supplier ?? item.supplier })),
    itemCount: draft.items.length,
    amount: draft.items.reduce((sum, item) => sum + item.final * (item.price ?? 0), 0),
  };
}

// 승인 안 하고 날짜가 지나 만료된 초안 (서버 EXPIRED, #79/#130)
drafts.push({ id: 0, targetDate: day(-3), createdAt: at(-4, 6, 0), status: 'expired', items: pastItems(4, 1.0).map((item) => ({ ...item, adjustmentReset: false, previousAdjusted: null })), itemCount: 0, amount: 0 });

const toSummary = ({ items, ...summary }: DraftDetail): DraftSummary => ({ ...summary, resetCount: items.filter((item) => item.adjustmentReset).length });

function findDraft(id: number) {
  const draft = drafts.find((entry) => entry.id === id);
  if (!draft) throw new Error('초안을 찾을 수 없어요.');
  return draft;
}

/** 만료 초안 승인·반려·수정 때 서버 409 detail 문구 */
const EXPIRED_MESSAGE = '날짜가 지나 만료된 초안입니다. 새 초안을 만들어 주세요.';

/** 지금 시각 (mock 생성 시각용) */
const nowAt = () => { const now = new Date(); return at(0, now.getHours(), now.getMinutes()); };

/** 예측이 없어 계산에서 빠진 메뉴 예시 (서버 skipped_menus 흉내) */
const SKIPPED_MENUS = ['녹차라떼'];

export const draftsMock = {
  /**
   * AI 초안 새로 만들기 (서버 POST /order-drafts/generate 흉내)
   * 오늘 대기 초안이 있으면 갱신: 우유 추천이 1,000ml 늘어남 → 사장님이 고쳐둔 값이면 초기화 (#78)
   */
  generate: (empty: boolean): DraftGenerateResult => {
    if (empty) return { message: '부족한 재료가 없어 새로 만들 초안이 없습니다.', created: false, draftId: null, skippedMenus: [], resetCount: 0, warnings: [] };
    // 서버처럼 이전 날짜의 대기 초안은 만료 (#79/#130)
    drafts.forEach((draft) => { if (draft.status === 'pending' && draft.createdAt.slice(0, 10) < day(0)) draft.status = 'expired'; });
    const today = drafts.find((draft) => draft.status === 'pending' && draft.createdAt.slice(0, 10) === day(0));
    if (today) {
      let resetCount = 0;
      today.items = today.items.map((item) => {
        if (item.productId !== 3) return item;
        const recommended = item.recommended + 1000;
        const edited = item.final !== item.recommended;
        if (edited) resetCount += 1;
        return { ...item, recommended, final: recommended, adjustmentReset: edited, previousAdjusted: edited ? item.final : null };
      });
      today.createdAt = nowAt();
      today.model = LGBM; // 다시 만들면 모델 정보가 채워짐
      return { message: '오늘 대기 중인 초안을 새 예측으로 갱신했습니다.', created: false, draftId: today.id, skippedMenus: SKIPPED_MENUS, resetCount, warnings: storeEventsMock.warnings() };
    }
    const draft: DraftDetail = {
      id: Math.max(0, ...drafts.map((entry) => entry.id)) + 1, targetDate: day(1), createdAt: nowAt(), status: 'pending',
      items: todayItems.map((item) => ({ ...item, final: item.recommended, adjustmentReset: false, previousAdjusted: null })), itemCount: 0, amount: 0, model: LGBM,
    };
    drafts.unshift(draft);
    return { message: '새 발주 초안을 만들었습니다.', created: true, draftId: draft.id, skippedMenus: SKIPPED_MENUS, resetCount: 0, warnings: storeEventsMock.warnings() };
  },
  list: () => drafts.map((draft) => toSummary(withTotals(draft))),
  get: (id: number) => withTotals(findDraft(id)),
  updateItem: (draftId: number, itemId: number, final: number) => {
    const draft = findDraft(draftId);
    if (draft.status === 'expired') throw new Error(EXPIRED_MESSAGE);
    // 다시 고치면(되돌리기 포함) 초기화 안내는 끝 (서버도 수정하면 adjustment_reset 꺼짐)
    draft.items = draft.items.map((item) => (item.id === itemId ? { ...item, final, adjustmentReset: false, previousAdjusted: null } : item));
    return withTotals(draft);
  },
  setStatus: (id: number, status: DraftStatus) => {
    const draft = findDraft(id);
    if (draft.status === 'expired') throw new Error(EXPIRED_MESSAGE);
    draft.status = status;
    return withTotals(draft);
  },
};
