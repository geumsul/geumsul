import type { DraftGenerateWarning, StoreEvent, StoreEventInput } from '../types';
import { at, day } from './time';
import { menusMock } from './menus';

/**
 * mock 매장 일정 (#142). 서버 #141 과 같은 검증·문구
 * - 단체 주문 = 분류 + 수량(>0), 행사 = 분류 + 배율(>0), 휴무 = 날짜만
 * - 분류는 판매 중인 메뉴가 있는 분류만 (없으면 400)
 * - 모레(+2)는 휴무와 단체 주문이 겹쳐서 초안 생성 때 경고가 나옴
 */
const events: StoreEvent[] = [
  { id: 1, eventDate: day(1), eventType: 'GROUP_ORDER', category: '음료', quantity: 40, multiplier: null, memo: '학원 단체 주문', createdAt: at(-1, 14, 0) },
  { id: 2, eventDate: day(2), eventType: 'CLOSED', category: null, quantity: null, multiplier: null, memo: '내부 공사', createdAt: at(-2, 10, 0) },
  { id: 3, eventDate: day(2), eventType: 'GROUP_ORDER', category: '디저트', quantity: 12, multiplier: null, memo: null, createdAt: at(-1, 9, 30) },
  { id: 4, eventDate: day(5), eventType: 'EVENT', category: '디저트', quantity: null, multiplier: 1.5, memo: '연말 케이크 행사', createdAt: at(-1, 16, 0) },
  { id: 5, eventDate: day(-3), eventType: 'GROUP_ORDER', category: '음료', quantity: 25, multiplier: null, memo: '지난 회의 케이터링', createdAt: at(-6, 11, 0) },
];
let nextId = 6;

/** 서버 오류처럼 detail 문구를 메시지로 던짐 */
const fail = (message: string): never => { throw new Error(message); };

const shortDate = (value: string) => `${Number(value.slice(5, 7))}/${Number(value.slice(8, 10))}`;
const typeName = { GROUP_ORDER: '단체 주문', EVENT: '행사' } as const;

export const storeEventsMock = {
  list: (period?: { from?: string | null; to?: string | null }) => {
    if (period?.from && period.to && period.from > period.to) fail('조회 시작일(from)이 종료일(to)보다 늦습니다.');
    return events
      .filter((event) => (!period?.from || event.eventDate >= period.from) && (!period?.to || event.eventDate <= period.to))
      .sort((a, b) => a.eventDate.localeCompare(b.eventDate) || a.id - b.id);
  },
  create: (input: StoreEventInput): StoreEvent => {
    if (!input.eventDate) fail('날짜를 입력해 주세요.');
    if (input.eventType !== 'CLOSED') {
      const categories = new Set(menusMock.list().map((menu) => menu.category).filter(Boolean));
      if (!input.category) fail('분류를 골라 주세요.');
      if (!categories.has(input.category!)) fail(`'${input.category}' 분류에 판매 중인 메뉴가 없습니다.`);
    }
    if (input.eventType === 'GROUP_ORDER' && !(Number(input.quantity) > 0)) fail('단체 주문 수량은 0보다 커야 합니다.');
    if (input.eventType === 'EVENT' && !(Number(input.multiplier) > 0)) fail('행사 배율은 0보다 커야 합니다.');
    const event: StoreEvent = {
      id: nextId++,
      eventDate: input.eventDate,
      eventType: input.eventType,
      category: input.eventType === 'CLOSED' ? null : input.category ?? null,
      quantity: input.eventType === 'GROUP_ORDER' ? Number(input.quantity) : null,
      multiplier: input.eventType === 'EVENT' ? Number(input.multiplier) : null,
      memo: input.memo?.trim() || null,
      createdAt: new Date().toISOString(),
    };
    events.push(event);
    return event;
  },
  remove: (id: number) => {
    const index = events.findIndex((event) => event.id === id);
    if (index < 0) fail('일정을 찾을 수 없습니다.');
    events.splice(index, 1);
  },
  /** 초안 생성 경고: 오늘 이후 휴무일에 단체 주문·행사가 같이 있으면 날짜마다 1건 (서버 #141 과 같은 규칙) */
  warnings: (): DraftGenerateWarning[] => {
    const upcoming = events.filter((event) => event.eventDate >= day(0));
    const closedDates = [...new Set(upcoming.filter((event) => event.eventType === 'CLOSED').map((event) => event.eventDate))].sort();
    return closedDates.flatMap((date) => {
      const others = upcoming.filter((event) => event.eventDate === date && event.eventType !== 'CLOSED');
      if (!others.length) return [];
      const counts = (['GROUP_ORDER', 'EVENT'] as const).map((type) => [type, others.filter((event) => event.eventType === type).length] as const).filter(([, count]) => count > 0);
      const what = counts.map(([type, count]) => `${typeName[type]} ${count}건`).join(', ');
      return [{
        code: 'EVENT_ON_CLOSED_DAY',
        eventDate: date,
        eventIds: upcoming.filter((event) => event.eventDate === date).map((event) => event.id),
        message: `${shortDate(date)} 휴무일에 ${what}이 함께 등록돼 있어 휴무(판매 0)로 계산했습니다. 날짜를 확인해 주세요.`,
      }];
    });
  },
};
