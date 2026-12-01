import type { ReactNode } from 'react';
import type { AsyncState } from '../hooks/useAsync';
import { Icon, type IconName } from './Icon';

/** 불러오는 중 */
export function LoadingState({ message = '불러오는 중이에요...' }: { message?: string }) {
  return (
    <div className="state-view" role="status">
      <span className="state-spinner" aria-hidden="true" />
      <p>{message}</p>
    </div>
  );
}

/** 에러. 다시 시도 버튼 있음 */
export function ErrorState({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div className="state-view state-error" role="alert">
      <span className="state-icon"><Icon name="alert" size={26} /></span>
      <strong>데이터를 불러오지 못했어요</strong>
      <p>{error.message}</p>
      {onRetry && <button type="button" onClick={onRetry}><Icon name="refresh" size={16} /> 다시 시도</button>}
    </div>
  );
}

/** 데이터 없음 */
export function EmptyState({ icon = 'items', title, description, action }: { icon?: IconName; title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="state-view state-empty">
      <span className="state-icon"><Icon name={icon} size={26} /></span>
      <strong>{title}</strong>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

/**
 * useAsync 결과 받아서 로딩 / 에러 / 빈 데이터 / 정상 화면 중 하나 그려줌
 * 사용: <AsyncView state={items} isEmpty={(list) => list.length === 0} empty={<EmptyState ... />}>{(list) => ...}</AsyncView>
 */
export function AsyncView<T>({ state, isEmpty, empty, children }: {
  state: AsyncState<T>;
  isEmpty?: (data: T) => boolean;
  empty?: ReactNode;
  children: (data: T) => ReactNode;
}) {
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  if (!state.loaded) return <LoadingState />;
  const data = state.data as T;
  if (isEmpty?.(data)) return <>{empty}</>;
  return <>{children(data)}</>;
}
