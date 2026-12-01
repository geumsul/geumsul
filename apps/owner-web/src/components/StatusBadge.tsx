import type { ReactNode } from 'react';
import type { DraftStatus, OrderStatus } from '../types';

/** 상태 배지. 여러 화면에서 같이 씀 */
export function StatusBadge({ children, tone = 'success' }: { children: ReactNode; tone?: 'success' | 'warning' | 'neutral' }) {
  return <span className={`status-badge badge-${tone}`}>{children}</span>;
}

/** 백엔드 상태값(영어) → 화면에 보여줄 한글 */
export const DRAFT_STATUS_LABEL: Record<DraftStatus, string> = {
  pending: '대기',
  approved: '승인',
  rejected: '반려',
  expired: '만료',
};

export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  ordered: '발주됨',
  partial: '부분 입고',
  received: '입고 완료',
};

/** 초안 상태 배지. CSS 클래스는 한글 라벨 그대로 씀 (.status-대기) */
export function DraftStatusBadge({ status }: { status: DraftStatus }) {
  const label = DRAFT_STATUS_LABEL[status];
  return <span className={`draft-status status-${label}`}>{label}</span>;
}

export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  const label = ORDER_STATUS_LABEL[status];
  return <span className={`order-status order-${label.replace(' ', '-')}`}><i />{label}</span>;
}
