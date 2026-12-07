import type { DashboardSummary } from '../types';
import { day } from './time';
import { draftsMock } from './drafts';
import { inventoryMock } from './inventory';
import { ordersMock } from './orders';

/** 최근 7일 카페 매출 (원). 서버처럼 오늘까지 7일, 오늘은 판매 업로드 전이라 0 (#123) */
const weeklySales = [612000, 548000, 583000, 571000, 604000, 698000, 0];

/** 대시보드는 다른 mock 데이터로 계산함 (화면끼리 숫자 맞게) */
export const dashboardMock = {
  summary: (empty: boolean): DashboardSummary => {
    const todayDraft = draftsMock.list().find((draft) => draft.status === 'pending') ?? null;
    const shortages = empty ? [] : inventoryMock.list()
      .filter((item) => item.stock < item.safetyStock)
      .map(({ itemId, name, detail, stock, safetyStock, unit }) => ({ itemId, name, detail, stock, safetyStock, unit }));
    return {
      pendingDraftsCount: empty ? 0 : draftsMock.list().filter((draft) => draft.status === 'pending').length,
      lowStockCount: shortages.length,
      shortages,
      todaySalesRevenue: empty ? null : weeklySales[weeklySales.length - 1],
      unreadAlertsCount: empty ? 0 : 2,
      todayDraft: empty || !todayDraft ? null : { id: todayDraft.id, itemCount: todayDraft.itemCount, amount: todayDraft.amount, status: todayDraft.status },
      weeklyOrderAmount: empty ? 0 : ordersMock.list().reduce((sum, order) => sum + (order.amount ?? 0), 0),
      weeklyOrderChangeRate: empty ? null : -6.2,
      weeklySales: empty ? [] : weeklySales.map((amount, index) => ({ date: day(index - 6), amount })),
    };
  },
};
