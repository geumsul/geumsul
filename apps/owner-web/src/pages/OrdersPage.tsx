import { useState } from 'react';
import { ordersApi } from '../api';
import type { OrderDetail, OrderStatus, OrderSummary } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatDate, formatMonthDay, formatRelative, formatTime } from '../utils/format';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { ORDER_STATUS_LABEL, OrderStatusBadge, StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';

/**
 * 발주 상세 + 입고 확인
 * MVP는 부분 입고 없음: 받은 수량 확인하고 한 번에 입고 완료 처리함
 * 받은 수량 기본값은 발주 수량. 덜 왔으면 고쳐서 기록하면 됨
 */
function OrderDetailView({ orderId, onBack, onChanged }: { orderId: number; onBack: () => void; onChanged: () => void }) {
  const order = useAsync(() => ordersApi.get(orderId), [orderId]);
  const [received, setReceived] = useState<Record<number, number>>({}); // 품목별 받은 수량 (안 고치면 발주 수량)
  const [memo, setMemo] = useState('');
  const [notice, setNotice] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const confirm = async (current: OrderDetail) => {
    setSaving(true);
    setError('');
    try {
      const items = current.items.map((item) => ({ orderItemId: item.id, quantity: received[item.id] ?? item.ordered }));
      order.setData(await ordersApi.receive(current.id, { items, memo }));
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
          const shortCount = current.items.filter((item) => (received[item.id] ?? item.ordered) < item.ordered).length;
          return <>
            <div className="order-detail-title"><div><h1>{current.supplier} 발주 상세</h1><p>발주번호 OF-{current.id} · {formatDate(current.orderedAt)} {formatTime(current.orderedAt)}</p></div><OrderStatusBadge status={current.status} /></div>
            {notice && <div className="receipt-success"><Icon name="check" size={18} /><span>{notice}</span><button onClick={() => setNotice('')} aria-label="안내 닫기"><Icon name="close" size={15} /></button></div>}
            <section className="order-info-strip">
              <div><span>거래처</span><strong>{current.supplier}</strong></div><div><span>입고 예정일</span><strong>{formatMonthDay(current.expectedDate)}</strong></div><div><span>발주 품목</span><strong>{current.itemCount}개</strong></div><div><span>총 발주 금액</span><strong>{current.amount.toLocaleString()}원</strong></div>
            </section>
            <section className="receipt-card">
              <div className="receipt-card-heading"><div><h2>{done ? '입고 내역' : '입고 확인'}</h2><p>{done ? '입고 완료된 발주예요.' : '물건을 받으면 수량을 확인하고 입고 확인을 눌러주세요. 덜 왔으면 받은 수량으로 고쳐주세요.'}</p></div></div>
              {current.items.length === 0 ? <EmptyState title="발주 품목이 없어요" /> : (
                <table className="receipt-table">
                  <thead><tr><th>품목명</th><th className="right">발주 수량</th><th className="right">받은 수량</th><th>상태</th></tr></thead>
                  <tbody>{current.items.map((item) => {
                    const value = received[item.id] ?? item.ordered;
                    return <tr key={item.id} className={done ? 'received-row' : ''}>
                      <td><div className="inventory-name"><span>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
                      <td className="right"><strong>{item.ordered.toLocaleString()} {item.unit}</strong></td>
                      <td className="right">{done
                        ? <span className="received-count">{item.received.toLocaleString()} {item.unit}</span>
                        : <div className={`receipt-input ${value < item.ordered ? 'short' : ''}`}><input type="number" min="0" step="1" value={value} disabled={saving} onChange={(event) => setReceived((prev) => ({ ...prev, [item.id]: Math.max(0, Number(event.target.value)) }))} /><span>{item.unit}</span></div>}
                      </td>
                      <td>{done ? <StatusBadge tone="success">입고 완료</StatusBadge> : value < item.ordered ? <StatusBadge tone="warning">덜 받음</StatusBadge> : <StatusBadge tone="neutral">확인 전</StatusBadge>}</td>
                    </tr>;
                  })}</tbody>
                </table>
              )}
              {!done && <>
                <div className="receipt-memo"><label><span>입고 메모 <small>선택</small></span><input value={memo} onChange={(event) => setMemo(event.target.value)} placeholder="예: 우유 1팩 파손돼서 1팩 덜 받음" /></label></div>
                {error && <p className="form-error receipt-error"><Icon name="alert" size={16} />{error}</p>}
                <div className="receipt-footer"><div><Icon name="alert" size={16} /><p><strong>입고 확인하면 재고에 바로 더해져요</strong><span>{shortCount > 0 ? `${shortCount}개 품목을 발주보다 적게 받았어요.` : '받은 수량이 발주 수량과 같아요.'}</span></p></div><button disabled={saving || current.items.length === 0} onClick={() => void confirm(current)}><Icon name="check" size={17} /> {saving ? '처리 중...' : '입고 확인'}</button></div>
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
