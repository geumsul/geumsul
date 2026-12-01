/**
 * 오더핏 사장님 웹 진입점
 * 로그인 → (매장 없으면) 매장 등록 → 대시보드
 * 토큰 있으면 새로고침해도 로그인 유지됨
 * TODO: react-router 붙여서 주소로 화면 나누기
 */
import { useCallback, useEffect, useState } from 'react';
import { authApi } from './api';
import type { Store, User } from './types';
import { ErrorState, LoadingState } from './components/StateView';
import { MockSwitcher } from './components/MockSwitcher';
import { AuthPage } from './pages/AuthPage';
import { OnboardingPage } from './pages/OnboardingPage';
import { DashboardLayout, type PageKey } from './layouts/DashboardLayout';

type Session =
  | { status: 'checking' }
  | { status: 'error'; error: Error }
  | { status: 'loggedOut' }
  | { status: 'noStore'; user: User; returnTo?: PageKey } // returnTo: 매장 등록 끝나면 돌아갈 화면
  | { status: 'ready'; user: User; store: Store; page?: PageKey };

export default function App() {
  const [session, setSession] = useState<Session>(() => (authApi.hasToken() ? { status: 'checking' } : { status: 'loggedOut' }));

  // 로그인 직후나 새로고침 때: 내 정보랑 매장 있는지 확인
  const loadSession = useCallback(async () => {
    setSession({ status: 'checking' });
    try {
      const { user, store } = await authApi.session();
      setSession(store ? { status: 'ready', user, store } : { status: 'noStore', user });
    } catch (error) {
      if (!authApi.hasToken()) setSession({ status: 'loggedOut' }); // 401이면 토큰 지워짐 → 로그인으로
      else setSession({ status: 'error', error: error instanceof Error ? error : new Error(String(error)) });
    }
  }, []);

  useEffect(() => {
    if (authApi.hasToken()) void loadSession();
  }, [loadSession]);

  const logout = () => {
    authApi.logout();
    setSession({ status: 'loggedOut' });
  };

  let screen;
  switch (session.status) {
    case 'checking':
      screen = <main className="app-center"><LoadingState message="로그인 정보를 확인하고 있어요..." /></main>;
      break;
    case 'error':
      screen = <main className="app-center"><ErrorState error={session.error} onRetry={() => void loadSession()} /><button className="app-center-link" onClick={logout}>로그인 화면으로</button></main>;
      break;
    case 'loggedOut':
      screen = <AuthPage onSuccess={() => void loadSession()} />;
      break;
    case 'noStore':
      screen = <OnboardingPage onComplete={(store) => setSession({ status: 'ready', user: session.user, store, page: session.returnTo })} />;
      break;
    case 'ready':
      screen = <DashboardLayout user={session.user} store={session.store} initialPage={session.page} onLogout={logout}
        onStoreChange={(store) => setSession({ ...session, store })}
        onRegisterStore={() => setSession({ status: 'noStore', user: session.user, returnTo: 'settings' })} />;
      break;
  }

  return <>{screen}<MockSwitcher /></>;
}
