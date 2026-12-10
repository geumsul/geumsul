import { useState } from 'react';
import { ordersApi } from '../api';
import type { OrderDetail, OrderPeriod, OrderStatus, OrderSummary } from '../types';
import { useAsync } from '../hooks/useAsync';
import { daysPast, formatDate, formatMonthDay, formatRelative, formatTime, formatWon, localDateString, todayString } from '../utils/format';

/** 입고 예정일이 지났는데 아직 입고 안 된 발주 (#95) */
const lateDays = (order: OrderSummary) => (order.status === 'ordered' && order.expectedDate ? Math.max(0, daysPast(order.expectedDate)) : 0);

/** 입고 예정일 표시: 날짜 + (지남 N일 / 오늘). 없으면 "-" */
function ExpectedDate({ order }: { order: OrderSummary }) {
  if (!order.expectedDate) return <>-</>;
  const late = lateDays(order);
  const today = order.status === 'ordered' && daysPast(order.expectedDate) === 0;
  return (
    <span className={`expected-date ${late > 0 ? 'late' : ''}`}>
      {formatMonthDay(order.expectedDate)}
      {late > 0 && <em className="late-badge">{late}일 지남</em>}
      {today && <em className="today-badge">오늘</em>}
    </span>
  );
}
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { ORDER_STATUS_LABEL, OrderStatusBadge, StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';

/** 금액 합계. 하나라도 금액 없으면(서버 미지원) null → "-" */
const sumAmount = (orders: OrderSummary[]) => (orders.some((order) => order.amount === null) ? null : orders.reduce((sum, order) => sum + (order.amount ?? 0), 0));

/**
 * 발주 상세 + 입고 확인
 * MVP는 부분 입고·메모 없음 (PM 결정): "전량 입고" 버튼 하나로 발주 수량 그대로 입고 처리
 */
function OrderDetailView({ orderId, onBack, onChanged }: { orderId: number; onBack: () => void; onChanged: () => void }) {
  const order = useAsync(() => ordersApi.get(orderId), [orderId]);
  const [notice, setNotice] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const confirm = async (current: OrderDetail) => {
    setSaving(true);
    setError('');
    try {
      order.setData(await ordersApi.receive(current.id));
      setNotice('입고 확인이 완료됐어요. 재고에 반영됐어요.');
      onChanged();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '입고 처리하지 못했어요.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="content order-history-detail">
      <section className="draft-detail-heading">
        <button onClick={onBack}><Icon name="arrow" size={18} /> 발주 내역으로</button>
      </section>
      <AsyncView state={order}>
        {(current) => {
          const done = current.status === 'received';
          return <>
            <div className="order-detail-title"><div><h1>{current.supplier ? `${current.supplier} 발주 상세` : '발주 상세'}</h1><p>발주번호 OF-{current.id} · {formatDate(current.orderedAt)} {formatTime(current.orderedAt)}</p></div><OrderStatusBadge status={current.status} /></div>
            {notice && <div className="receipt-success"><Icon name="check" size={18} /><span>{notice}</span><button onClick={() => setNotice('')} aria-label="안내 닫기"><Icon name="close" size={15} /></button></div>}
            <section className="order-info-strip">
              <div><span>거래처</span><strong>{current.supplier || '-'}</strong></div><div><span>입고 예정일</span><strong><ExpectedDate order={current} /></strong>{current.expectedDate && current.items.length > 1 && <small className="expected-basis">가장 늦은 품목 기준</small>}</div><div><span>발주 품목</span><strong>{current.items.length}개</strong></div><div><span>총 발주 금액</span><strong>{formatWon(current.amount)}{current.amount !== null && '원'}</strong></div>
            </section>
            {lateDays(current) > 0 && current.expectedDate && (
              <div className="order-late-notice" role="alert">
                <Icon name="alert" size={18} />
                <div><strong>입고 예정일({formatMonthDay(current.expectedDate)})이 {lateDays(current)}일 지났어요</strong><p>물건을 받았으면 아래 전량 입고를 눌러주세요. 아직 안 왔으면 거래처에 확인해보세요.</p></div>
              </div>
            )}
            <section className="receipt-card">
              <div className="receipt-card-heading"><div><h2>{done ? '입고 내역' : '입고 확인'}</h2><p>{done ? '입고 완료된 발주예요.' : '물건을 다 받으면 전량 입고를 눌러주세요. 발주 수량 그대로 재고에 더해져요.'}</p></div></div>
              {current.items.length === 0 ? <EmptyState title="발주 품목이 없어요" /> : (
                <table className="receipt-table">
                  <thead><tr><th>품목명</th><th className="right">발주 수량</th><th>입고 예정</th><th className="right">받은 수량</th><th>상태</th></tr></thead>
                  <tbody>{current.items.map((item) => {
                    return <tr key={item.id} className={done ? 'received-row' : ''}>
                      <td><div className="inventory-name"><span>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
                      <td className="right"><strong>{item.ordered.toLocaleString()} {item.unit}</strong></td>
                      <td>{item.expectedDate ? formatMonthDay(item.expectedDate) : '-'}</td>
                      <td className="right">{done ? <span className="received-count">{item.received.toLocaleString()} {item.unit}</span> : '-'}</td>
                      <td>{done ? <StatusBadge tone="success">입고 완료</StatusBadge> : <StatusBadge tone="neutral">입고 전</StatusBadge>}</td>
                    </tr>;
                  })}</tbody>
                </table>
              )}
              {!done && <>
                {error && <p className="form-error receipt-error"><Icon name="alert" size={16} />{error}</p>}
                <div className="receipt-footer"><div><Icon name="alert" size={16} /><p><strong>입고 확인하면 재고에 바로 더해져요</strong><span>{current.items.length}개 품목을 발주 수량 그대로 입고 처리해요.</span></p></div><button disabled={saving || current.items.length === 0} onClick={() => void confirm(current)}><Icon name="check" size={17} /> {saving ? '처리 중...' : '전량 입고'}</button></div>
              </>}
            </section>
          </>;
        }}
      </AsyncView>
    </div>
  );
}

const FILTERS = ['all', 'ordered', 'received'] as const;
type Filter = (typeof FILTERS)[number];

/* ---------- 조회 기간 (#124) ---------- */

/** 이번 달 기준 offset달의 1일 ~ 마지막 날 (한국 날짜). offset -1 = 지난 달 */
function monthRange(offset: number): { from: string; to: string } {
  const [year, month] = todayString().split('-').map(Number);
  const first = new Date(year, month - 1 + offset, 1);
  const last = new Date(year, month + offset, 0);
  const text = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  return { from: text(first), to: text(last) };
}

const PERIOD_PRESETS = [
  { key: 'thisMonth', label: '이번 달', period: (): OrderPeriod => monthRange(0) },
  { key: 'lastMonth', label: '지난 달', period: (): OrderPeriod => monthRange(-1) },
  { key: 'threeMonths', label: '최근 3개월', period: (): OrderPeriod => ({ from: monthRange(-2).from, to: monthRange(0).to }) },
  { key: 'all', label: '전체', period: (): OrderPeriod => ({ from: null, to: null }) },
] as const;
type PeriodPreset = (typeof PERIOD_PRESETS)[number]['key'] | 'custom';

/** 발주 내역. 날짜별로 묶어서 보여줌 */
/** onOpenDrafts: 발주가 하나도 없을 때 "발주 초안 보기" 버튼 (#144) */
export function OrdersPage({ onOpenDrafts }: { onOpenDrafts?: () => void }) {
  const [preset, setPreset] = useState<PeriodPreset>('thisMonth');
  const [period, setPeriod] = useState<OrderPeriod>(() => monthRange(0)); // 기본: 이번 달
  // 시작일이 종료일보다 늦으면 서버가 400 → 보내지 않고 화면에서 안내
  const invalid = !!period.from && !!period.to && period.from > period.to;
  const orders = useAsync(() => (invalid ? Promise.resolve<OrderSummary[]>([]) : ordersApi.list(period)), [period.from, period.to, invalid]);
  const summary = useAsync(() => ordersApi.summary(), []); // 이번 달 건수·금액·입고 대기 (#120)
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>('all');

  const reloadAll = () => { orders.reload(); summary.reload(); };
  if (selectedId !== null) return <OrderDetailView orderId={selectedId} onBack={() => setSelectedId(null)} onChanged={reloadAll} />;

  const pickPreset = (key: (typeof PERIOD_PRESETS)[number]['key']) => {
    setPreset(key);
    setPeriod(PERIOD_PRESETS.find((entry) => entry.key === key)!.period());
  };
  const editDate = (side: 'from' | 'to', value: string) => {
    setPreset('custom');
    setPeriod((current) => ({ ...current, [side]: value || null }));
  };

  const month = summary.data;
  const monthName = month ? `${Number(month.month.slice(5, 7))}월` : '이번 달';
  const list = orders.data ?? [];
  const lateCount = list.filter((order) => lateDays(order) > 0).length;
  const countOf = (status: OrderStatus) => list.filter((order) => order.status === status).length;
  const periodText = period.from || period.to ? `${period.from ? formatDate(period.from) : '처음'} ~ ${period.to ? formatDate(period.to) : '오늘'}` : '전체 기간';

  return (
    <div className="content order-history-page">
      <PageHeading title="발주 내역" description="거래처별 발주와 입고 진행 상태를 확인하세요." />
      {/* 이번 달 집계 (서버 GET /orders/summary). 불러오기 전·실패면 "-" */}
      <section className="order-history-summary">
        <div><span><Icon name="history" size={20} /></span><p>{monthName} 발주<strong>{month ? month.orderCount : '-'}{month && <small>건</small>}</strong></p></div>
        <div><span><Icon name="inventory" size={20} /></span><p>{monthName} 입고 대기<strong>{month ? month.pendingCount : '-'}{month && <small>건</small>}</strong></p>{lateCount > 0 && <em className="late-count">예정일 지남 {lateCount}건</em>}</div>
        <div><span><Icon name="check" size={20} /></span><p>{monthName} 발주 금액<strong>{month ? formatWon(month.totalAmount) : '-'}{month && month.totalAmount !== null && <small>원</small>}</strong></p></div>
      </section>
      <div className="order-history-toolbar">
        <div>{FILTERS.map((value) => (
          <button className={filter === value ? 'active' : ''} onClick={() => setFilter(value)} key={value}>
            {value === 'all' ? '전체' : ORDER_STATUS_LABEL[value]}<span>{value === 'all' ? list.length : countOf(value)}</span>
          </button>
        ))}</div>
        <div className="order-period" role="group" aria-label="조회 기간">
          {PERIOD_PRESETS.map((entry) => <button key={entry.key} className={preset === entry.key ? 'active' : ''} onClick={() => pickPreset(entry.key)}>{entry.label}</button>)}
          <label className={invalid ? 'invalid' : ''}>
            <input type="date" aria-label="조회 시작일" value={period.from ?? ''} onChange={(event) => editDate('from', event.target.value)} />
            <i>~</i>
            <input type="date" aria-label="조회 종료일" value={period.to ?? ''} onChange={(event) => editDate('to', event.target.value)} />
          </label>
        </div>
      </div>
      {invalid && <p className="order-period-error" role="alert">조회 시작일이 종료일보다 늦어요. 기간을 다시 골라주세요.</p>}
      {!invalid && <AsyncView state={orders} isEmpty={(rows) => rows.length === 0}
        empty={preset === 'all'
          ? <EmptyState icon="history" title="아직 발주 내역이 없어요" description="발주 초안을 승인하면 거래처별로 발주가 만들어져요."
              action={onOpenDrafts && <button type="button" onClick={onOpenDrafts}>발주 초안 보기</button>} />
          : <EmptyState icon="history" title="이 기간에 발주가 없어요" description={`${periodText} 사이에 한 발주가 없어요. 다른 기간을 골라보세요.`}
              action={<button type="button" onClick={() => pickPreset('all')}>전체 기간 보기</button>} />}>
        {(rows) => {
          const visible = filter === 'all' ? rows : rows.filter((order) => order.status === filter);
          const grouped = visible.reduce<Record<string, OrderSummary[]>>((result, order) => {
            const key = localDateString(order.orderedAt); // UTC 시각이라 한국 날짜로 바꿔서 묶음
            return { ...result, [key]: [...(result[key] ?? []), order] };
          }, {});
          return <>
            <section className="grouped-orders">
              {visible.length === 0 && <EmptyState icon="history" title="해당 상태의 발주가 없어요" description="다른 상태를 골라보세요." action={<button type="button" onClick={() => setFilter('all')}>전체 발주 보기</button>} />}
              {Object.entries(grouped).map(([date, dateOrders]) => <div className="order-date-group" key={date}>
                <div className="order-group-date"><strong>{formatDate(date)}</strong><span>발주 {dateOrders.length}건{sumAmount(dateOrders) !== null && ` · 총 ${formatWon(sumAmount(dateOrders))}원`}</span></div>
                <div className="order-history-table-wrap"><table className="order-history-table">
                  <thead><tr><th>발주일</th><th>거래처</th><th className="right">품목 수</th><th className="right">발주 금액</th><th>상태</th><th>입고 예정</th><th /></tr></thead>
                  <tbody>{dateOrders.map((order) => <tr key={order.id} className={lateDays(order) > 0 ? 'late-row' : ''} onClick={() => setSelectedId(order.id)}>
                    <td><strong>{formatRelative(order.orderedAt)}</strong><small>OF-{order.id}</small></td>
                    <td>{order.supplier ? <><span className="supplier-order-icon">{order.supplier.slice(0, 1)}</span><strong>{order.supplier}</strong></> : '-'}</td>
                    <td className="right">{order.itemCount !== null ? `${order.itemCount}개` : '-'}</td><td className="right order-amount">{order.amount !== null ? `${formatWon(order.amount)}원` : '-'}</td>
                    <td><OrderStatusBadge status={order.status} /></td><td><ExpectedDate order={order} /></td><td><button aria-label="상세 보기"><Icon name="chevron" size={17} /></button></td>
                  </tr>)}</tbody>
                </table></div>
              </div>)}
            </section>
          </>;
        }}
      </AsyncView>}
    </div>
  );
}
