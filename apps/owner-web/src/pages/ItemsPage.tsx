import { useState, type FormEvent } from 'react';
import { itemsApi, type ItemOptions } from '../api';
import type { Item, ItemInput } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatWon } from '../utils/format';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { AsyncView, EmptyState, ErrorState, LoadingState } from '../components/StateView';

/** 숫자 칸. 비워두면 null */
const optionalNumber = (value: FormDataEntryValue | null) => (value === null || String(value).trim() === '' ? null : Number(value));

/** 품목 추가·수정 패널 (오른쪽에서 나옴). item 없으면 새로 추가 */
function ItemPanel({ item, onClose, onSaved }: { item: Item | null; onClose: () => void; onSaved: (item: Item) => void }) {
  const options = useAsync<ItemOptions>(() => itemsApi.options(), []);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const title = item ? '품목 수정' : '새 품목 추가';

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const input: ItemInput = {
      name: String(data.get('itemName')).trim(),
      category: String(data.get('category') ?? ''),
      unit: String(data.get('unit')),
      packSize: optionalNumber(data.get('packSize')),
      unitPrice: optionalNumber(data.get('unitPrice')),
      safetyStock: Number(data.get('safetyStock')),
      leadTimeDays: Number(data.get('leadTime')),
      supplier: String(data.get('supplier')),
    };
    setSaving(true);
    setError('');
    try {
      onSaved(item ? await itemsApi.update(item.id, input) : await itemsApi.create(input));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '저장하지 못했어요.');
      setSaving(false);
    }
  };

  return (
    <div className="panel-layer">
      <button className="panel-backdrop" aria-label={`${title} 닫기`} onClick={onClose} />
      <aside className="item-panel" aria-label={title}>
        <div className="panel-header">
          <div><h2>{title}</h2><p>발주에 사용할 품목 정보를 입력해주세요.</p></div>
          <button aria-label="닫기" onClick={onClose}><Icon name="close" /></button>
        </div>
        {options.error ? <ErrorState error={options.error} onRetry={options.reload} /> : !options.data ? <LoadingState /> : (
          <form onSubmit={submit}>
            <div className="panel-form-body">
              <label className="panel-field"><span>품목명 <em>필수</em></span><input name="itemName" placeholder="예: 연유" defaultValue={item?.name} required autoFocus /></label>
              <label className="panel-field"><span>카테고리 <em>선택</em></span>
                <select name="category" defaultValue={item?.category ?? ''}>
                  <option value="">선택 안 함</option>
                  {options.data.categories.map((category) => <option key={category}>{category}</option>)}
                </select>
              </label>
              <div className="panel-field-row">
                <label className="panel-field"><span>기본 단위 <em>필수</em></span>
                  <select name="unit" defaultValue={item?.unit || options.data.units[0]}>{options.data.units.map((unit) => <option key={unit}>{unit}</option>)}</select>
                </label>
                <label className="panel-field"><span>안전재고 <em>필수</em></span><div className="input-unit"><input name="safetyStock" type="number" min="0" step="0.001" defaultValue={item?.safetyStock ?? 5} required /><small>기본 단위</small></div></label>
              </div>
              <div className="panel-field-row">
                <label className="panel-field"><span>묶음 단위 <em>선택</em></span><div className="input-unit"><input name="packSize" type="number" min="0.001" step="0.001" placeholder="예: 1000" defaultValue={item?.packSize ?? ''} /><small>기본 단위</small></div></label>
                <label className="panel-field"><span>묶음 단가 <em>선택</em></span><div className="input-unit"><input name="unitPrice" type="number" min="0" step="1" placeholder="예: 2900" defaultValue={item?.unitPrice ?? ''} /><small>원</small></div></label>
              </div>
              <small>거래처에서 주문하는 묶음(팩·봉·박스) 1개에 든 양과 가격이에요. 예: 우유 1팩 = 1000 ml, 2900원. 발주 금액 계산에 써요.</small>
              <label className="panel-field"><span>리드타임 <em>필수</em></span><div className="input-unit"><input name="leadTime" type="number" min="0" defaultValue={item?.leadTimeDays ?? 1} required /><small>일</small></div><small>주문 후 입고까지 걸리는 기간이에요.</small></label>
              <label className="panel-field"><span>거래처 <em>필수</em></span>
                <select name="supplier" defaultValue={item?.supplier ?? ''} required>
                  <option value="" disabled>거래처를 선택해주세요</option>
                  {options.data.suppliers.map((supplier) => <option key={supplier}>{supplier}</option>)}
                </select>
              </label>
              <div className="panel-tip"><Icon name="sparkle" size={18} /><p><strong>안전재고와 리드타임이 중요한 이유</strong><span>AI가 품절 없이 필요한 시점에 입고되도록 발주량과 날짜를 계산할 때 사용해요.</span></p></div>
              {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
            </div>
            <div className="panel-footer"><button type="button" onClick={onClose}>취소</button><button type="submit" disabled={saving}>{saving ? '저장 중...' : '품목 저장하기'}</button></div>
          </form>
        )}
      </aside>
    </div>
  );
}

/** 품목 관리 */
export function ItemsPage() {
  const items = useAsync(() => itemsApi.list(), []);
  const [search, setSearch] = useState('');
  // undefined: 패널 닫힘 / null: 새 품목 / Item: 그 품목 수정
  const [panelItem, setPanelItem] = useState<Item | null | undefined>(undefined);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const saved = (item: Item) => {
    items.setData((list) => (list.some((entry) => entry.id === item.id) ? list.map((entry) => (entry.id === item.id ? item : entry)) : [...list, item]));
    if (!items.data) items.reload();
    setPanelItem(undefined);
  };

  const remove = async (item: Item) => {
    if (!window.confirm(`'${item.name}' 품목을 삭제할까요?\n재고·발주 기록은 그대로 남아요.`)) return;
    setDeletingId(item.id);
    try {
      await itemsApi.remove(item.id);
      items.setData((list) => list.filter((entry) => entry.id !== item.id));
    } catch (reason) {
      // 메뉴 레시피에 쓰이는 품목이면 서버가 409로 이유를 알려줌
      window.alert(reason instanceof Error ? reason.message : '삭제하지 못했어요.');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="content item-management">
      <PageHeading title="품목 관리" description="발주할 재료(원두, 우유, 컵 등)와 거래 조건을 관리하세요."
        action={<button className="add-item-button" onClick={() => setPanelItem(null)}><Icon name="plus" size={18} /> 품목 추가</button>} />
      <section className="item-list-card">
        <AsyncView state={items} isEmpty={(list) => list.length === 0}
          empty={<EmptyState title="등록된 품목이 없어요" description="원두, 우유, 컵 같은 재료를 추가하면 AI가 발주량을 계산할 수 있어요."
            action={<button type="button" onClick={() => setPanelItem(null)}><Icon name="plus" size={16} /> 첫 품목 추가하기</button>} />}>
          {(list) => {
            const keyword = search.toLowerCase();
            const filtered = list.filter((item) => [item.name, item.category, item.supplier].some((value) => value.toLowerCase().includes(keyword)));
            return <>
              <div className="item-toolbar">
                <div><h2>등록 품목</h2><span>총 {list.length}개</span></div>
                <label className="item-search"><Icon name="search" size={19} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="품목명, 카테고리, 거래처 검색" />{search && <button onClick={() => setSearch('')} aria-label="검색어 지우기"><Icon name="close" size={15} /></button>}</label>
              </div>
              <div className="items-table-wrap">
                <table className="items-table">
                  <thead><tr><th>품목명</th><th>카테고리</th><th>단위</th><th>묶음 단위</th><th className="right">묶음 단가</th><th className="right">안전재고</th><th className="right">리드타임</th><th>거래처</th><th aria-label="관리" /></tr></thead>
                  <tbody>
                    {filtered.map((item) => (
                      <tr key={item.id}>
                        <td><div className="managed-name"><span>{item.name.slice(0, 1)}</span><strong>{item.name}</strong></div></td>
                        <td>{item.category ? <span className="category-badge">{item.category}</span> : '-'}</td>
                        <td><strong>{item.unit || '-'}</strong></td>
                        <td>{item.packSize ? `${item.packSize.toLocaleString()} ${item.unit}` : '-'}</td>
                        <td className="right">{item.unitPrice !== null ? `${formatWon(item.unitPrice)}원` : '-'}</td>
                        <td className="right"><strong>{item.safetyStock.toLocaleString()} {item.unit}</strong></td>
                        <td className="right">{item.leadTimeDays}일</td>
                        <td>{item.supplier ? <span className="supplier-name"><i />{item.supplier}</span> : '-'}</td>
                        <td><div className="inventory-actions"><button onClick={() => setPanelItem(item)}>수정</button><button disabled={deletingId === item.id} onClick={() => void remove(item)}>{deletingId === item.id ? '삭제 중...' : '삭제'}</button></div></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {filtered.length === 0 && <EmptyState icon="search" title="검색 결과가 없어요" description="다른 검색어로 다시 찾아보세요." />}
              </div>
              {/* TODO: 페이지네이션 모양만 있음 */}
              <div className="item-list-footer"><span>전체 {list.length}개 중 {filtered.length}개 표시</span><div><button disabled><Icon name="chevron" size={15} /></button><button className="current">1</button><button disabled><Icon name="chevron" size={15} /></button></div></div>
            </>;
          }}
        </AsyncView>
      </section>
      {panelItem !== undefined && <ItemPanel key={panelItem?.id ?? 'new'} item={panelItem} onClose={() => setPanelItem(undefined)} onSaved={saved} />}
    </div>
  );
}
