import { useState } from 'react';
import { ordersApi } from '../api';
import type { OrderDetail, OrderStatus, OrderSummary } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatDate, formatMonthDay, formatRelative, formatTime } from '../utils/format';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { ORDER_STATUS_LABEL, OrderStatusBadge, StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';

/** 발주 상세 + 입고 처리. 부분 입고 됨 */
function OrderDetailView({ orderId, onBack, onChanged }: { orderId: number; onBack: () => void; onChanged: () => void }) {
  const order = useAsync(() => ordersApi.get(orderId), [orderId]);
  const [incoming, setIncoming] = useState<Record<number, number>>({}); // 품목별 이번 입고 수량
  const [memo, setMemo] = useState('');
  const [notice, setNotice] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const receive = async (current: OrderDetail) => {
    const items = Object.entries(incoming).filter(([, quantity]) => quantity > 0).map(([id, quantity]) => ({ orderItemId: Number(id), quantity }));
    if (items.length === 0) return;
    setSaving(true);
    setError('');
    try {
      order.setData(await ordersApi.receive(current.id, { items, memo }));
      setIncoming({});
      setMemo('');
      setNotice(`${items.length}개 품목 입고 처리가 완료됐어요.`);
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
          const inputCount = Object.values(incoming).filter((quantity) => quantity > 0).length;
          return <>
            <div className="order-detail-title"><div><h1>{current.supplier} 발주 상세</h1><p>발주번호 OF-{current.id} · {formatDate(current.orderedAt)} {formatTime(current.orderedAt)}</p></div><OrderStatusBadge status={current.status} /></div>
            {notice && <div className="receipt-success"><Icon name="check" size={18} /><span>{notice}</span><button onClick={() => setNotice('')} aria-label="안내 닫기"><Icon name="close" size={15} /></button></div>}
            <section className="order-info-strip">
              <div><span>거래처</span><strong>{current.supplier}</strong></div><div><span>입고 예정일</span><strong>{formatMonthDay(current.expectedDate)}</strong></div><div><span>발주 품목</span><strong>{current.itemCount}개</strong></div><div><span>총 발주 금액</span><strong>{current.amount.toLocaleString()}원</strong></div>
            </section>
            <section className="receipt-card">
              <div className="receipt-card-heading"><div><h2>품목별 입고 처리</h2><p>실제로 받은 수량을 입력해주세요. 일부 품목만 먼저 입고 처리할 수 있어요.</p></div><div className="receipt-legend"><span><i /> 입고 완료</span><span><i /> 미입고 수량</span></div></div>
              {current.items.length === 0 ? <EmptyState title="발주 품목이 없어요" /> : (
                <table className="receipt-table">
                  <thead><tr><th>품목명</th><th className="right">발주 수량</th><th className="right">누적 입고</th><th className="right">미입고</th><th>입고 상태</th><th className="right">이번 입고 수량</th></tr></thead>
                  <tbody>{current.items.map((item) => {
                    const remaining = Math.max(0, item.ordered - item.received);
                    const complete = remaining === 0;
                    return <tr key={item.id} className={complete ? 'received-row' : ''}>
                      <td><div className="inventory-name"><span>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
                      <td className="right"><strong>{item.ordered} {item.unit}</strong></td>
                      <td className="right received-count">{item.received} {item.unit}</td>
                      <td className={`right ${remaining ? 'remaining-count' : ''}`}>{remaining} {item.unit}</td>
                      <td>{complete ? <StatusBadge tone="success">입고 완료</StatusBadge> : item.received > 0 ? <StatusBadge tone="warning">부분 입고</StatusBadge> : <StatusBadge tone="neutral">미입고</StatusBadge>}</td>
                      <td className="right"><div className="receipt-input"><input type="number" min="0" max={remaining} step="0.1" value={incoming[item.id] ?? ''} disabled={complete || saving} placeholder="0" onChange={(event) => setIncoming((prev) => ({ ...prev, [item.id]: Math.min(remaining, Number(event.target.value)) }))} /><span>{item.unit}</span></div></td>
                    </tr>;
                  })}</tbody>
                </table>
              )}
              <div className="receipt-memo"><label><span>입고 메모 <small>선택</small></span><input value={memo} onChange={(event) => setMemo(event.target.value)} placeholder="예: 우유 2개는 내일 추가 입고 예정" /></label></div>
              {error && <p className="form-error receipt-error"><Icon name="alert" size={16} />{error}</p>}
              <div className="receipt-footer"><div><Icon name="alert" size={16} /><p><strong>부분 입고도 가능해요</strong><span>입고되지 않은 수량은 이후에 이어서 처리할 수 있습니다.</span></p></div><p>입고할 품목 <strong>{inputCount}</strong>개</p><button disabled={inputCount === 0 || saving} onClick={() => void receive(current)}><Icon name="check" size={17} /> {saving ? '처리 중...' : '입고 처리'}</button></div>
            </section>
          </>;
        }}
      </AsyncView>
    </div>
  );
}

const FILTERS = ['all', 'ordered', 'partial', 'received'] as const;
type Filter = (typeof FILTERS)[number];

/** 발주 내역. 날짜별로 묶어서 보여줌 */
export function OrdersPage() {
  const orders = useAsync(() => ordersApi.list(), []);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>('all');

  if (selectedId !== null) return <OrderDetailView orderId={selectedId} onBack={() => setSelectedId(null)} onChanged={orders.reload} />;

  return (
    <div className="content order-history-page">
      <PageHeading title="발주 내역" description="거래처별 발주와 입고 진행 상태를 확인하세요." />
      <AsyncView state={orders} isEmpty={(list) => list.length === 0}
        empty={<EmptyState icon="history" title="아직 발주 내역이 없어요" description="발주 초안을 승인하면 거래처별로 발주가 만들어져요." />}>
        {(list) => {
          const countOf = (status: OrderStatus) => list.filter((order) => order.status === status).length;
          const visible = filter === 'all' ? list : list.filter((order) => order.status === filter);
          const grouped = visible.reduce<Record<string, OrderSummary[]>>((result, order) => {
            const key = order.orderedAt.slice(0, 10);
            return { ...result, [key]: [...(result[key] ?? []), order] };
          }, {});
          return <>
            <section className="order-history-summary">
              <div><span><Icon name="history" size={20} /></span><p>전체 발주<strong>{list.length}<small>건</small></strong></p></div>
              <div><span><Icon name="inventory" size={20} /></span><p>입고 대기<strong>{list.length - countOf('received')}<small>건</small></strong></p></div>
              <div><span><Icon name="check" size={20} /></span><p>전체 발주 금액<strong>{list.reduce((sum, order) => sum + order.amount, 0).toLocaleString()}<small>원</small></strong></p></div>
            </section>
            {/* TODO: 조회 기간 선택 기능 */}
            <div className="order-history-toolbar">
              <div>{FILTERS.map((value) => (
                <button className={filter === value ? 'active' : ''} onClick={() => setFilter(value)} key={value}>
                  {value === 'all' ? '전체' : ORDER_STATUS_LABEL[value]}<span>{value === 'all' ? list.length : countOf(value)}</span>
                </button>
              ))}</div>
            </div>
            <section className="grouped-orders">
              {visible.length === 0 && <EmptyState icon="history" title="해당 상태의 발주가 없어요" />}
              {Object.entries(grouped).map(([date, dateOrders]) => <div className="order-date-group" key={date}>
                <div className="order-group-date"><strong>{formatDate(date)}</strong><span>{dateOrders.length}개 거래처 · 총 {dateOrders.reduce((sum, order) => sum + order.amount, 0).toLocaleString()}원</span></div>
                <div className="order-history-table-wrap"><table className="order-history-table">
                  <thead><tr><th>발주일</th><th>거래처</th><th className="right">품목 수</th><th className="right">발주 금액</th><th>상태</th><th>입고 예정</th><th /></tr></thead>
                  <tbody>{dateOrders.map((order) => <tr key={order.id} onClick={() => setSelectedId(order.id)}>
                    <td><strong>{formatRelative(order.orderedAt)}</strong><small>OF-{order.id}</small></td>
                    <td><span className="supplier-order-icon">{order.supplier.slice(0, 1)}</span><strong>{order.supplier}</strong></td>
                    <td className="right">{order.itemCount}개</td><td className="right order-amount">{order.amount.toLocaleString()}원</td>
                    <td><OrderStatusBadge status={order.status} /></td><td>{formatMonthDay(order.expectedDate)}</td><td><button aria-label="상세 보기"><Icon name="chevron" size={17} /></button></td>
                  </tr>)}</tbody>
                </table></div>
              </div>)}
            </section>
          </>;
        }}
      </AsyncView>
    </div>
  );
}
