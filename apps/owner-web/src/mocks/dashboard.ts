import type { DashboardSummary } from '../types';
import { day } from './time';
import { draftsMock } from './drafts';
import { inventoryMock } from './inventory';
import { ordersMock } from './orders';

const weeklySales = [1280000, 1050000, 1420000, 1580000, 1490000, 1760000, 1920000];

/** 대시보드는 다른 mock 데이터로 계산함 (화면끼리 숫자 맞게) */
export const dashboardMock = {
  summary: (empty: boolean): DashboardSummary => {
    const todayDraft = draftsMock.list().find((draft) => draft.status === 'pending') ?? null;
    return {
      todayDraft: empty || !todayDraft ? null : { id: todayDraft.id, itemCount: todayDraft.itemCount, amount: todayDraft.amount, status: todayDraft.status },
      shortages: empty ? [] : inventoryMock.list()
        .filter((item) => item.stock < item.safetyStock)
        .map(({ itemId, name, detail, stock, safetyStock, unit }) => ({ itemId, name, detail, stock, safetyStock, unit })),
      weeklyOrderAmount: empty ? 0 : ordersMock.list().reduce((sum, order) => sum + order.amount, 0),
      weeklyOrderChangeRate: empty ? null : -6.2,
      weeklySales: empty ? [] : weeklySales.map((amount, index) => ({ date: day(index - 6), amount })),
      weather: empty ? null : { region: '서울 마포구', temperature: 18, summary: '오후 비 예보' },
    };
  },
};
