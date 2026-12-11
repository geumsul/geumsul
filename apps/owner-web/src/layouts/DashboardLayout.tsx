import { useState } from 'react';
import { alertsApi, draftsApi } from '../api';
import type { Store, User } from '../types';
import { useAsync } from '../hooks/useAsync';
import { Icon, type IconName } from '../components/Icon';
import { HomePage } from '../pages/HomePage';
import { DraftsPage } from '../pages/DraftsPage';
import { OrdersPage } from '../pages/OrdersPage';
import { InventoryPage } from '../pages/InventoryPage';
import { ItemsPage } from '../pages/ItemsPage';
import { SuppliersPage } from '../pages/SuppliersPage';
import { MenusPage } from '../pages/MenusPage';
import { SalesUploadPage } from '../pages/SalesUploadPage';
import { ModelPerformancePage } from '../pages/ModelPerformancePage';
import { StoreSettingsPage } from '../pages/StoreSettingsPage';
import { StoreEventsPage } from '../pages/StoreEventsPage';

export type PageKey = 'home' | 'drafts' | 'orders' | 'inventory' | 'items' | 'suppliers' | 'menus' | 'events' | 'sales' | 'performance' | 'settings';

/** 사이드바 메뉴. TODO: react-router 붙이면 path도 같이 두기 */
const MENU: { key: PageKey; label: string; icon: IconName }[] = [
  { key: 'home', label: '홈', icon: 'home' },
  { key: 'drafts', label: '발주 초안', icon: 'draft' },
  { key: 'orders', label: '발주 내역', icon: 'history' },
  { key: 'inventory', label: '재고', icon: 'inventory' },
  { key: 'items', label: '품목 관리', icon: 'items' },
  { key: 'suppliers', label: '거래처', icon: 'truck' },
  { key: 'menus', label: '메뉴·레시피', icon: 'coffee' },
  { key: 'events', label: '매장 일정', icon: 'calendar' },
  { key: 'sales', label: '판매 업로드', icon: 'upload' },
  { key: 'performance', label: '예측 성능', icon: 'chart' },
  { key: 'settings', label: '매장 설정', icon: 'settings' },
];

/** 로그인 후 전체 틀 (사이드바 + 상단바 + 가운데 화면) */
export function DashboardLayout({ user, store, initialPage = 'home', onStoreChange, onRegisterStore, onLogout }: {
  user: User | null;
  initialPage?: PageKey; // 처음 열 화면 (매장 설정에서 매장 등록하고 돌아올 때 settings)
  store: Store;
  onStoreChange: (store: Store) => void;
  onRegisterStore: () => void; // 매장 등록 화면으로 보냄
  onLogout: () => void;
}) {
  const [page, setPage] = useState<PageKey>(initialPage);
  const [eventFocus, setEventFocus] = useState<number[]>([]); // 초안 경고에서 넘어온 일정 id (#142)
  // 대기 중인 초안 개수 (메뉴 배지). 화면 바뀌거나 초안 승인/반려하면 다시 확인함
  const drafts = useAsync(() => draftsApi.list(), [page]);
  const pendingCount = drafts.data?.filter((draft) => draft.status === 'pending').length ?? 0;
  // 안 읽은 알림 개수 (종 배지). 실패해도 화면엔 영향 없게 배지만 안 보임
  const alerts = useAsync(() => alertsApi.unreadCount(), [page]);
  const unread = alerts.data ?? 0;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><span /><span /><span /></div>
          <span>OrderFit</span>
        </div>
        <nav aria-label="주요 메뉴">
          {MENU.map((item) => (
            <button key={item.key} className={`nav-item ${page === item.key ? 'active' : ''}`} onClick={() => { setEventFocus([]); setPage(item.key); }}>
              <Icon name={item.icon} />
              <span>{item.label}</span>
              {item.key === 'drafts' && pendingCount > 0 && <em>{pendingCount}</em>}
            </button>
          ))}
        </nav>
        {/* TODO: 고객센터 번호 예시임 */}
        <div className="sidebar-help">
          <div className="help-icon">?</div>
          <strong>도움이 필요하신가요?</strong>
          <p>평일 09:00–18:00</p>
          <button>고객센터 02-1234-5678</button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          {/* TODO: 매장 선택은 모양만 있음. 알림은 개수 배지만 (목록 화면은 아직 없음) */}
          <div className="store-selector">
            <span className="store-avatar">{store.name.slice(0, 1)}</span>
            <div><small>현재 매장</small><strong>{store.name}</strong></div>
          </div>
          <div className="header-actions">
            <button className="notification" aria-label={unread > 0 ? `안 읽은 알림 ${unread}개` : '알림'}><Icon name="bell" />{unread > 0 && <em className="notification-count">{unread > 99 ? '99+' : unread}</em>}</button>
            <div className="divider" />
            <div className="profile"><span>{user?.name.slice(0, 1) ?? '?'}</span><div><strong>{user ? `${user.name}님` : ''}</strong><small>사장님</small></div></div>
            <button className="logout-button" onClick={onLogout}><Icon name="logout" size={17} /> 로그아웃</button>
          </div>
        </header>

        {page === 'home' && <HomePage user={user} onNavigate={setPage} />}
        {page === 'drafts' && <DraftsPage onChanged={drafts.reload} onOpenEvents={(ids) => { setEventFocus(ids); setPage('events'); }} />}
        {page === 'orders' && <OrdersPage onOpenDrafts={() => setPage('drafts')} />}
        {page === 'inventory' && <InventoryPage onOpenItems={() => setPage('items')} />}
        {page === 'items' && <ItemsPage onOpenSuppliers={() => setPage('suppliers')} />}
        {page === 'suppliers' && <SuppliersPage />}
        {page === 'menus' && <MenusPage />}
        {page === 'events' && <StoreEventsPage focusIds={eventFocus} onOpenMenus={() => setPage('menus')} />}
        {page === 'sales' && <SalesUploadPage onOpenInventory={() => setPage('inventory')} />}
        {page === 'performance' && <ModelPerformancePage />}
        {page === 'settings' && <StoreSettingsPage onStoreChange={onStoreChange} onRegisterStore={onRegisterStore} />}
      </main>
    </div>
  );
}
