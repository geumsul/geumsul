import { useEffect, useState, type FormEvent } from 'react';
import { menusApi, storeEventsApi } from '../api';
import type { StoreEvent, StoreEventType } from '../types';
import { useAsync } from '../hooks/useAsync';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { AsyncView, EmptyState } from '../components/StateView';
import { formatDate, formatWeekday, todayString } from '../utils/format';
import './StoreEventsPage.css';

/**
 * 매장 일정 (#142). 단체 주문·행사·휴무를 등록하면 그날 발주 초안에 반영됨 (서버 #141)
 * 스타일은 index.css 가 다른 PR과 겹치지 않게 StoreEventsPage.css 에 따로 둠
 */

export const EVENT_TYPE_LABEL: Record<StoreEventType, string> = { GROUP_ORDER: '단체 주문', EVENT: '행사', CLOSED: '휴무' };
const TYPE_HELP: Record<StoreEventType, string> = {
  GROUP_ORDER: '정해진 개수만큼 더 팔릴 때 (예: 학원 단체 음료 40잔)',
  EVENT: '평소보다 몇 배 더 팔릴 때 (예: 행사 기간 디저트 1.5배)',
  CLOSED: '가게를 쉬는 날. 그날 판매는 0으로 계산해요',
};
const TYPES: StoreEventType[] = ['GROUP_ORDER', 'EVENT', 'CLOSED'];
/** 같은 날·같은 유형·같은 분류가 또 있으면 서버가 이렇게 합쳐 계산함 (#141) */
const DUPLICATE_HELP: Record<StoreEventType, string> = {
  GROUP_ORDER: '같이 등록하면 수량을 더해서 계산해요.',
  EVENT: '같이 등록하면 배율을 곱해서 계산해요 (1.5배 + 2배 → 3배).',
  CLOSED: '휴무는 여러 개 등록해도 한 번 쉬는 것과 같아요.',
};

/** 어제 날짜 (지난 일정 조회 끝) */
function yesterday() {
  const [year, month, date] = todayString().split('-').map(Number);
  const value = new Date(year, month - 1, date - 1);
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;
}

/** 수량·배율 칸 */
const amountText = (event: StoreEvent) =>
  event.eventType === 'GROUP_ORDER' && event.quantity != null ? `${event.quantity.toLocaleString()}개`
    : event.eventType === 'EVENT' && event.multiplier != null ? `${event.multiplier}배`
      : '-';

/** 일정 추가 창. 유형에 따라 입력칸이 바뀜: 단체 주문 = 분류+수량, 행사 = 분류+배율, 휴무 = 날짜만 */
function StoreEventModal({ categories, onClose, onSaved }: { categories: string[]; onClose: () => void; onSaved: (event: StoreEvent) => void }) {
  const [eventType, setEventType] = useState<StoreEventType>('GROUP_ORDER');
  const [eventDate, setEventDate] = useState(todayString());
  const [category, setCategory] = useState(categories[0] ?? '');
  const [quantity, setQuantity] = useState('');
  const [multiplier, setMultiplier] = useState('1.5');
  const [memo, setMemo] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [duplicate, setDuplicate] = useState<StoreEvent | null>(null); // 같은 날·유형·분류 일정이 이미 있음 → 한 번 더 누르면 등록
  const needsCategory = eventType !== 'CLOSED';
  const today = todayString();

  const submit = async (formEvent: FormEvent) => {
    formEvent.preventDefault();
    setError('');
    if (needsCategory && !category) return setError('분류를 골라주세요. 메뉴·레시피에서 메뉴 분류를 먼저 등록해야 해요.');
    // 지난 날짜는 초안에 반영 안 됨 (서버는 등록은 받아줌, #141) → 화면에서 막음
    if (eventDate < today) return setError('지난 날짜는 발주 초안에 반영되지 않아요. 오늘 이후 날짜를 골라주세요.');
    setSaving(true);
    try {
      // 같은 날·같은 유형·같은 분류가 있으면 확인 (서버는 합쳐서 계산: 단체 주문은 수량 더함, 행사는 배율 곱함, 휴무는 한 번)
      if (!duplicate) {
        const sameDay = await storeEventsApi.list({ from: eventDate, to: eventDate });
        const found = sameDay.find((entry) => entry.eventType === eventType && (eventType === 'CLOSED' || entry.category === category));
        if (found) { setDuplicate(found); return; }
      }
      const saved = await storeEventsApi.create({
        eventDate, eventType, memo,
        category: needsCategory ? category : undefined,
        quantity: eventType === 'GROUP_ORDER' ? Number(quantity) : undefined,
        multiplier: eventType === 'EVENT' ? Number(multiplier) : undefined,
      });
      onSaved(saved);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '일정을 등록하지 못했어요.'); // 서버 detail 그대로
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="inventory-modal-layer" role="presentation">
      <button type="button" className="inventory-modal-backdrop" aria-label="모달 닫기" onClick={onClose} />
      <section className="inventory-modal store-event-modal" role="dialog" aria-modal="true" aria-labelledby="store-event-modal-title">
        <div className="inventory-modal-header">
          <div className="modal-icon"><Icon name="calendar" size={22} /></div>
          <div><h2 id="store-event-modal-title">매장 일정 추가</h2><p>등록한 일정은 그날 발주 초안에 반영돼요.</p></div>
          <button type="button" className="modal-close" onClick={onClose} aria-label="닫기"><Icon name="close" size={18} /></button>
        </div>
        <form onSubmit={(formEvent) => void submit(formEvent)}>
          <div className="modal-field">
            <span>유형</span>
            <div className="event-type-picker" role="radiogroup" aria-label="일정 유형">
              {TYPES.map((type) => (
                <button key={type} type="button" role="radio" aria-checked={eventType === type} className={`event-type-${type} ${eventType === type ? 'active' : ''}`} onClick={() => { setEventType(type); setError(''); setDuplicate(null); }}>{EVENT_TYPE_LABEL[type]}</button>
              ))}
            </div>
            <small className="event-type-help">{TYPE_HELP[eventType]}</small>
          </div>
          <div className="supplier-modal-row">
            <label className="modal-field">
              <span>날짜</span>
              <input className="modal-input" type="date" min={today} value={eventDate} onChange={(event) => { setEventDate(event.target.value); setDuplicate(null); }} required />
            </label>
            {needsCategory && <label className="modal-field">
              <span>메뉴 분류</span>
              {categories.length > 0
                ? <select className="modal-input" value={category} onChange={(event) => { setCategory(event.target.value); setDuplicate(null); }} required>{categories.map((value) => <option key={value} value={value}>{value}</option>)}</select>
                : <input className="modal-input" value="" disabled placeholder="메뉴 분류가 없어요" />}
            </label>}
          </div>
          {eventType === 'GROUP_ORDER' && <label className="modal-field">
            <span>단체 주문 수량 (메뉴 개수)</span>
            <input className="modal-input" type="number" min="1" step="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="예: 40" required />
          </label>}
          {eventType === 'EVENT' && <label className="modal-field">
            <span>평소 대비 배율</span>
            <input className="modal-input" type="number" min="0.1" step="0.1" value={multiplier} onChange={(event) => setMultiplier(event.target.value)} placeholder="예: 1.5" required />
            <small className="event-type-help">1.5 = 평소의 1.5배 팔릴 것 같을 때</small>
          </label>}
          <label className="modal-field">
            <span>메모 (선택)</span>
            <input className="modal-input" value={memo} onChange={(event) => setMemo(event.target.value)} placeholder="예: 학원 단체 주문" maxLength={200} />
          </label>
          {duplicate && <p className="event-duplicate" role="alert"><Icon name="alert" size={16} /><span>이미 등록된 일정이 있어요 ({EVENT_TYPE_LABEL[duplicate.eventType]}{duplicate.category ? ` · ${duplicate.category}` : ''}{amountText(duplicate) !== '-' ? ` ${amountText(duplicate)}` : ''}).
            {' '}{DUPLICATE_HELP[eventType]} 그래도 등록하려면 한 번 더 눌러주세요.</span></p>}
          {error && <p className="form-error" role="alert"><Icon name="alert" size={16} />{error}</p>}
          <div className="inventory-modal-actions"><button type="button" onClick={onClose}>취소</button><button type="submit" disabled={saving}>{saving ? '등록 중...' : duplicate ? '그래도 등록하기' : '일정 등록하기'}</button></div>
        </form>
      </section>
    </div>
  );
}

/**
 * 매장 일정 화면
 * focusIds: 초안 생성 경고(휴무일 겹침)에서 넘어온 일정 id → 강조
 */
export function StoreEventsPage({ focusIds = [], onOpenMenus }: { focusIds?: number[]; onOpenMenus?: () => void }) {
  const [tab, setTab] = useState<'upcoming' | 'past'>('upcoming');
  const events = useAsync(() => storeEventsApi.list(tab === 'upcoming' ? { from: todayString() } : { to: yesterday() }), [tab]);
  const menus = useAsync(() => menusApi.list(), []);
  const [adding, setAdding] = useState(false);
  const [confirmingId, setConfirmingId] = useState<number | null>(null); // 삭제 한 번 더 누르면 지움
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [error, setError] = useState('');

  // 분류는 실제 메뉴 분류에서 (#102 방식): 중복 제거, 빈 값 제외
  const categories = [...new Set((menus.data ?? []).map((menu) => menu.category?.trim() ?? '').filter(Boolean))];

  useEffect(() => { if (focusIds.length) setTab('upcoming'); }, [focusIds]);

  const remove = async (event: StoreEvent) => {
    if (confirmingId !== event.id) return setConfirmingId(event.id);
    setDeletingId(event.id);
    setError('');
    try {
      await storeEventsApi.remove(event.id);
      events.setData((list) => list.filter((entry) => entry.id !== event.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '일정을 삭제하지 못했어요.');
    } finally {
      setDeletingId(null);
      setConfirmingId(null);
    }
  };

  const saved = (event: StoreEvent) => {
    setAdding(false);
    // 지난 날짜로 등록했으면 지난 일정 탭에서 보이게
    const upcoming = event.eventDate >= todayString();
    if ((tab === 'upcoming') !== upcoming) setTab(upcoming ? 'upcoming' : 'past');
    else events.reload();
  };

  const addButton = <button className="add-item-button" onClick={() => setAdding(true)}><Icon name="plus" size={18} /> 일정 추가</button>;

  return (
    <div className="content item-management store-events-page">
      <PageHeading title="매장 일정" description="단체 주문·행사·휴무를 미리 등록하면 그날 발주 초안에 반영돼요." action={addButton} />
      {focusIds.length > 0 && <p className="event-focus-notice" role="status"><Icon name="alert" size={16} />휴무일과 겹친 일정을 표시했어요. 날짜를 확인해주세요.</p>}
      {error && <p className="form-error" role="alert"><Icon name="alert" size={16} />{error}</p>}
      <section className="item-list-card">
        <div className="item-toolbar">
          <div className="event-tabs" role="tablist" aria-label="일정 기간">
            <button role="tab" aria-selected={tab === 'upcoming'} className={tab === 'upcoming' ? 'active' : ''} onClick={() => setTab('upcoming')}>다가오는 일정</button>
            <button role="tab" aria-selected={tab === 'past'} className={tab === 'past' ? 'active' : ''} onClick={() => setTab('past')}>지난 일정</button>
          </div>
        </div>
        <AsyncView state={events} isEmpty={(list) => list.length === 0}
          empty={tab === 'upcoming'
            ? <EmptyState icon="calendar" title="다가오는 일정이 없어요" description="단체 주문이나 행사, 휴무가 잡히면 미리 등록해두세요. 그날 발주 초안에 반영돼요."
                action={<button type="button" onClick={() => setAdding(true)}><Icon name="plus" size={16} /> 일정 추가하기</button>} />
            : <EmptyState icon="calendar" title="지난 일정이 없어요" description="지난 날짜의 일정이 여기에 모여요." action={<button type="button" onClick={() => setTab('upcoming')}>다가오는 일정 보기</button>} />}>
          {(list) => {
            // 같은 날 휴무와 다른 일정이 겹치면 표시 (서버는 휴무로 계산)
            const closedDates = new Set(list.filter((event) => event.eventType === 'CLOSED').map((event) => event.eventDate));
            return (
              <div className="items-table-wrap">
                <table className="items-table store-events-table">
                  <thead><tr><th>날짜</th><th>유형</th><th>분류</th><th className="right">수량·배율</th><th>메모</th><th aria-label="관리" /></tr></thead>
                  <tbody>{list.map((event) => {
                    const clash = event.eventType !== 'CLOSED' && closedDates.has(event.eventDate);
                    return (
                      <tr key={event.id} className={`${focusIds.includes(event.id) ? 'event-focus-row' : ''}`}>
                        <td><strong>{formatDate(event.eventDate)}</strong><small className="event-weekday">{formatWeekday(event.eventDate)}</small></td>
                        <td><span className={`event-type-badge event-type-${event.eventType}`}>{EVENT_TYPE_LABEL[event.eventType]}</span>{clash && <small className="event-clash">휴무일과 겹침</small>}</td>
                        <td>{event.category ?? '-'}</td>
                        <td className="right">{amountText(event)}</td>
                        <td className="event-memo">{event.memo || '-'}</td>
                        <td><div className="inventory-actions">
                          <button className={confirmingId === event.id ? 'danger' : ''} disabled={deletingId !== null} onClick={() => void remove(event)} onBlur={() => setConfirmingId((current) => (current === event.id ? null : current))}>
                            {deletingId === event.id ? '삭제 중...' : confirmingId === event.id ? '삭제 확인' : '삭제'}
                          </button>
                        </div></td>
                      </tr>
                    );
                  })}</tbody>
                </table>
              </div>
            );
          }}
        </AsyncView>
      </section>
      {menus.data && categories.length === 0 && <p className="event-menu-hint"><Icon name="alert" size={15} />단체 주문·행사는 메뉴 분류로 등록해요. 메뉴에 분류가 없으면 휴무만 등록할 수 있어요.
        {onOpenMenus && <button type="button" onClick={onOpenMenus}>메뉴·레시피로 가기</button>}</p>}
      {adding && <StoreEventModal categories={categories} onClose={() => setAdding(false)} onSaved={saved} />}
    </div>
  );
}
