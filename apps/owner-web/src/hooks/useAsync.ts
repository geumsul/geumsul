import { useCallback, useEffect, useState, type DependencyList } from 'react';

export type AsyncState<T> = {
  data: T | null;
  loaded: boolean; // 한 번이라도 성공했는지 (data가 원래 null일 수도 있어서 따로 둠)
  error: Error | null;
  loading: boolean;
  reload: () => void;
  setData: (update: T | ((current: T) => T)) => void; // 저장 후 화면만 바로 고칠 때 씀
};

/**
 * API 불러오는 거 공통 처리. 로딩·에러·데이터 상태 한 번에 관리함
 * 사용: const items = useAsync(() => itemsApi.list(), []);
 */
export function useAsync<T>(load: () => Promise<T>, deps: DependencyList): AsyncState<T> {
  const [data, setDataState] = useState<T | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false; // 화면 나간 뒤에 응답 오면 무시
    setLoading(true);
    setError(null);
    load()
      .then((result) => { if (!cancelled) { setDataState(result); setLoaded(true); } })
      .catch((reason: unknown) => { if (!cancelled) setError(reason instanceof Error ? reason : new Error(String(reason))); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [...deps, version]); // load 함수는 deps로 대신 관리함

  const reload = useCallback(() => setVersion((current) => current + 1), []);
  const setData = useCallback((update: T | ((current: T) => T)) => {
    setDataState((current) => {
      if (typeof update !== 'function') return update;
      return current === null ? current : (update as (value: T) => T)(current);
    });
    setLoaded(true);
  }, []);

  return { data, loaded, error, loading, reload, setData };
}
