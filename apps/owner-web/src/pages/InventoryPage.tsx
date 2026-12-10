import { useState } from 'react';
import { inventoryApi } from '../api';
import type { InventoryChangeMode, InventoryItem } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatRelative } from '../utils/format';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';

/** 재고 모달. adjust는 수량 덮어쓰기, dispose는 폐기 수량만큼 빼기 */
function InventoryModal({ item, mode, onClose, onSaved }: { item: InventoryItem; mode: InventoryChangeMode; onClose: () => void; onSaved: (item: InventoryItem) => void }) {
  const [quantity, setQuantity] = useState(mode === 'adjust' ? String(item.stock) : '');
  const [memo, setMemo] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const isDisposal = mode === 'dispose';

  const save = async () => {
    setSaving(true);
    setError('');
    try {
      onSaved(await inventoryApi.change({ itemId: item.itemId, mode, quantity: Number(quantity), memo }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '저장하지 못했어요.');
      setSaving(false);
    }
  };

  return (
    <div className="inventory-modal-layer" role="presentation">
      <button className="inventory-modal-backdrop" aria-label="모달 닫기" onClick={onClose} />
      <section className="inventory-modal" role="dialog" aria-modal="true" aria-labelledby="inventory-modal-title">
        <div className="inventory-modal-header">
          <div className={isDisposal ? 'modal-icon danger' : 'modal-icon'}><Icon name={isDisposal ? 'alert' : 'inventory'} size={22} /></div>
          <div><h2 id="inventory-modal-title">{isDisposal ? '재고 폐기' : '실사 수량 조정'}</h2><p>{isDisposal ? '폐기할 수량과 사유를 기록해주세요.' : '실제로 확인한 재고 수량을 입력해주세요.'}</p></div>
          <button aria-label="닫기" onClick={onClose}><Icon name="close" size={20} /></button>
        </div>
        <div className="modal-item-summary">
          <span>{item.name.slice(0, 1)}</span>
          <div><strong>{item.name}</strong><small>{item.detail}</small></div>
          <p>현재고<strong>{item.stock.toLocaleString()} {item.unit}</strong></p>
        </div>
        <form onSubmit={(event) => { event.preventDefault(); void save(); }}>
          <label className="modal-field">
            <span>{isDisposal ? '폐기 수량' : '실제 재고 수량'} <em>필수</em></span>
            <div className="modal-quantity"><input type="number" min="0" max={isDisposal ? item.stock : undefined} step="0.1" value={quantity} onChange={(event) => setQuantity(event.target.value)} autoFocus required /><b>{item.unit}</b></div>
            {isDisposal && <small>현재고보다 많은 수량은 폐기할 수 없어요.</small>}
          </label>
          <label className="modal-field">
            <span>{isDisposal ? '폐기 사유 및 메모' : '조정 메모'} <em>{isDisposal ? '필수' : '선택'}</em></span>
            <textarea value={memo} onChange={(event) => setMemo(event.target.value)} placeholder={isDisposal ? '예: 우유 2팩 유통기한 지나서 폐기' : '예: 마감 후 재고 실사'} required={isDisposal} maxLength={100} />
            <small className="memo-count">{memo.length} / 100자</small>
          </label>
          {quantity && (
            <div className={`stock-preview ${isDisposal ? 'dispose-preview' : ''}`}>
              <span>조정 후 예상 재고</span>
              <strong>{(isDisposal ? Math.max(0, item.stock - Number(quantity)) : Number(quantity)).toLocaleString()} {item.unit}</strong>
            </div>
          )}
          {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
          <div className="inventory-modal-actions"><button type="button" onClick={onClose}>취소</button><button className={isDisposal ? 'dispose-submit' : ''} type="submit" disabled={saving}>{saving ? '저장 중...' : isDisposal ? '폐기 처리하기' : '수량 조정하기'}</button></div>
        </form>
      </section>
    </div>
  );
}

/** 재고 현황 */
/** onOpenItems: 재고가 비었을 때 "품목 추가하기" 버튼 (#144) */
export function InventoryPage({ onOpenItems }: { onOpenItems?: () => void }) {
  const inventory = useAsync(() => inventoryApi.list(), []);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | 'low'>('all');
  const [modal, setModal] = useState<{ item: InventoryItem; mode: InventoryChangeMode } | null>(null);

  return (
    <div className="content inventory-page">
      <PageHeading title="재고 현황" description="품목별 현재 재고와 안전재고 상태를 확인하세요." />
      <AsyncView state={inventory} isEmpty={(list) => list.length === 0}
        empty={<section className="inventory-card"><EmptyState icon="inventory" title="재고에 보일 품목이 없어요" description="품목을 등록하고 입고 처리를 하면 여기에서 재고를 확인할 수 있어요." action={onOpenItems && <button type="button" onClick={onOpenItems}>품목 추가하기</button>} /></section>}>
        {(list) => {
          // 서버가 부족 여부(is_low_stock) 주면 그거 쓰고, 없으면 직접 계산
          const isLow = (item: InventoryItem) => item.isLow ?? item.stock < item.safetyStock;
          const lowCount = list.filter(isLow).length;
          const filtered = list.filter((item) => item.name.includes(search) && (filter === 'all' || isLow(item)));
          return <>
            <section className="inventory-summary">
              <button className={filter === 'all' ? 'selected' : ''} onClick={() => setFilter('all')}><span className="inventory-summary-icon"><Icon name="inventory" size={21} /></span><p>전체 품목<strong>{list.length}<small>개</small></strong></p></button>
              <button className={`low-summary ${filter === 'low' ? 'selected' : ''}`} onClick={() => setFilter('low')}><span className="inventory-summary-icon"><Icon name="alert" size={21} /></span><p>재고 부족<strong>{lowCount}<small>개</small></strong></p>{lowCount > 0 && <em>확인 필요</em>}</button>
            </section>
            <section className="inventory-card">
              <div className="inventory-toolbar">
                <div><h2>품목별 재고</h2><span>안전재고 미만 품목은 빨간색으로 표시돼요.</span></div>
                <label className="item-search"><Icon name="search" size={19} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="품목명 검색" />{search && <button onClick={() => setSearch('')} aria-label="검색어 지우기"><Icon name="close" size={15} /></button>}</label>
              </div>
              <table className="inventory-table">
                <thead><tr><th>품목명</th><th className="right">현재고</th><th>단위</th><th className="right">안전재고</th><th>상태</th><th>최근 변경</th><th>재고 관리</th></tr></thead>
                <tbody>{filtered.map((item) => {
                  const low = isLow(item);
                  return <tr key={item.itemId} className={low ? 'low-row' : ''}>
                    <td><div className="inventory-name"><span className={low ? 'low' : ''}>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small></div></div></td>
                    <td className={`right current-stock ${low ? 'low' : ''}`}><strong>{item.stock.toLocaleString()}</strong></td>
                    <td>{item.unit}</td>
                    <td className="right">{item.safetyStock.toLocaleString()} {item.unit}</td>
                    <td><StatusBadge tone={low ? 'warning' : 'success'}>{low ? '부족' : '정상'}</StatusBadge></td>
                    <td className="updated-cell">{item.updatedAt ? formatRelative(item.updatedAt) : '-'}</td>
                    <td><div className="inventory-actions"><button onClick={() => setModal({ item, mode: 'adjust' })}>실사 조정</button><button onClick={() => setModal({ item, mode: 'dispose' })}>폐기</button></div></td>
                  </tr>;
                })}</tbody>
              </table>
              {filtered.length === 0 && <EmptyState icon="search" title="표시할 품목이 없어요" description="검색어나 필터를 다시 확인해주세요." />}
              <div className="inventory-footer"><span>총 {filtered.length}개 품목</span><p><i /> 정상 {list.length - lowCount}개 <i /> 부족 {lowCount}개</p></div>
            </section>
          </>;
        }}
      </AsyncView>
      {modal && <InventoryModal item={modal.item} mode={modal.mode} onClose={() => setModal(null)}
        onSaved={(saved) => { inventory.setData((list) => list.map((entry) => (entry.itemId === saved.itemId ? saved : entry))); setModal(null); }} />}
    </div>
  );
}
