import { useState, type FormEvent } from 'react';
import { FEATURES, itemsApi, menusApi } from '../api';
import type { Item, Menu, MenuInput } from '../types';
import { useAsync } from '../hooks/useAsync';
import { MENU_CATEGORIES } from '../constants';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { AsyncView, EmptyState, ErrorState, LoadingState } from '../components/StateView';

// 메뉴 분류는 서버에 아직 없음 (#57). 생기면 FEATURES에서 켜짐
const SHOW_CATEGORY = FEATURES.menuCategory;
const priceText = (price: number | null) => (price === null ? '-' : `${price.toLocaleString()}원`);

type RecipeRow = { key: number; itemId: number | ''; quantity: string };

let rowKey = 0; // 레시피 줄 구분용 key
const newRow = (itemId: number | '' = '', quantity = ''): RecipeRow => ({ key: ++rowKey, itemId, quantity });

/** 메뉴 추가·수정 폼. menu 없으면 새로 추가 */
function MenuEditor({ menu, items, onCancel, onSaved }: { menu: Menu | null; items: Item[]; onCancel: () => void; onSaved: (menu: Menu) => void }) {
  const [name, setName] = useState(menu?.name ?? '');
  const [category, setCategory] = useState(menu?.category ?? MENU_CATEGORIES[0]);
  const [price, setPrice] = useState(menu?.price != null ? String(menu.price) : '');
  const [rows, setRows] = useState<RecipeRow[]>(() => (menu?.recipe.length ? menu.recipe.map((line) => newRow(line.itemId, String(line.quantity))) : [newRow()]));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const updateRow = (key: number, patch: Partial<RecipeRow>) => setRows((current) => current.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  const unitOf = (itemId: number | '') => items.find((item) => item.id === itemId)?.unit ?? '';

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const filled = rows.filter((row) => row.itemId !== '');
    const ids = filled.map((row) => row.itemId);
    if (filled.length === 0) return setError('재료를 하나 이상 넣어주세요.');
    if (new Set(ids).size !== ids.length) return setError('같은 재료가 두 번 들어갔어요. 한 줄로 합쳐주세요.');
    if (filled.some((row) => !(Number(row.quantity) > 0))) return setError('재료 사용량은 0보다 커야 해요.');
    const input: MenuInput = {
      name: name.trim(),
      category: SHOW_CATEGORY ? category : '',
      price: price === '' ? null : Number(price), // 비워두면 가격 없음
      recipe: filled.map((row) => ({ itemId: Number(row.itemId), quantity: Number(row.quantity) })),
    };
    setSaving(true);
    setError('');
    try {
      onSaved(menu ? await menusApi.update(menu, input) : await menusApi.create(input));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '저장하지 못했어요.');
      setSaving(false);
    }
  };

  return (
    <form className="menu-detail-card menu-editor" onSubmit={submit}>
      <div className="menu-detail-heading"><div><h2>{menu ? '메뉴 수정' : '새 메뉴 추가'}</h2><p>한 잔(한 개) 만들 때 드는 재료 양을 적어주세요.</p></div></div>
      <div className="menu-editor-body">
        <div className="menu-editor-row">
          <label className="panel-field"><span>메뉴명 <em>필수</em></span><input value={name} onChange={(event) => setName(event.target.value)} placeholder="예: 바닐라라떼" required autoFocus /></label>
          {SHOW_CATEGORY && <label className="panel-field"><span>분류 <em>필수</em></span><select value={category} onChange={(event) => setCategory(event.target.value)}>{MENU_CATEGORIES.map((value) => <option key={value}>{value}</option>)}</select></label>}
          <label className="panel-field"><span>판매가 <em>선택</em></span><div className="input-unit"><input type="number" min="0" step="100" value={price} onChange={(event) => setPrice(event.target.value)} placeholder="5000" /><small>원</small></div></label>
        </div>
        <div className="recipe-editor">
          <div className="recipe-editor-title"><strong>레시피 (재료 사용량)</strong><span>판매 데이터 올리면 이 양으로 재료 사용량을 계산해요.</span></div>
          {rows.map((row) => (
            <div className="recipe-editor-line" key={row.key}>
              <select aria-label="재료" value={row.itemId} onChange={(event) => updateRow(row.key, { itemId: event.target.value ? Number(event.target.value) : '' })}>
                <option value="">재료 선택</option>
                {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
              <div className="input-unit"><input aria-label="사용량" type="number" min="0" step="any" value={row.quantity} onChange={(event) => updateRow(row.key, { quantity: event.target.value })} placeholder="0" /><small>{unitOf(row.itemId) || '단위'}</small></div>
              <button type="button" className="recipe-remove" aria-label="이 재료 빼기" disabled={rows.length === 1} onClick={() => setRows((current) => current.filter((entry) => entry.key !== row.key))}><Icon name="trash" size={17} /></button>
            </div>
          ))}
          <button type="button" className="recipe-add" onClick={() => setRows((current) => [...current, newRow()])}><Icon name="plus" size={16} /> 재료 추가</button>
          {items.length === 0 && <p className="recipe-hint">등록된 재료가 없어요. 품목 관리에서 재료부터 추가해주세요.</p>}
        </div>
        {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
      </div>
      <div className="panel-footer"><button type="button" onClick={onCancel}>취소</button><button type="submit" disabled={saving}>{saving ? '저장 중...' : '메뉴 저장하기'}</button></div>
    </form>
  );
}

/** 선택한 메뉴 레시피 보기. 삭제는 한 번 더 확인함 */
function MenuDetail({ menu, onEdit, onDeleted }: { menu: Menu; onEdit: () => void; onDeleted: (id: number) => void }) {
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');

  const remove = async () => {
    setDeleting(true);
    setError('');
    try {
      await menusApi.remove(menu.id);
      onDeleted(menu.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '삭제하지 못했어요.');
      setDeleting(false);
    }
  };

  return (
    <section className="menu-detail-card">
      <div className="menu-detail-heading">
        <div>{SHOW_CATEGORY && menu.category && <span className="category-badge">{menu.category}</span>}<h2>{menu.name}</h2><p>판매가 {priceText(menu.price)} · 재료 {menu.recipe.length}개</p></div>
        <div className="menu-detail-actions">
          {confirming
            ? <><span>판매 중지할까요?</span><button className="menu-edit-button" disabled={deleting} onClick={() => setConfirming(false)}>취소</button><button className="menu-delete-button" disabled={deleting} onClick={() => void remove()}>{deleting ? '삭제 중...' : '삭제'}</button></>
            : <><button className="menu-delete-button" onClick={() => setConfirming(true)}>삭제</button><button className="menu-edit-button" onClick={onEdit}>수정</button></>}
        </div>
      </div>
      {error && <p className="form-error menu-delete-error"><Icon name="alert" size={16} />{error}</p>}
      {menu.recipe.length === 0 ? <EmptyState icon="coffee" title="레시피가 비어 있어요" description="수정을 눌러 재료 사용량을 넣어주세요." /> : (
        <table className="recipe-table">
          <thead><tr><th>재료</th><th className="right">한 잔당 사용량</th></tr></thead>
          <tbody>{menu.recipe.map((line) => (
            <tr key={line.itemId}><td><div className="managed-name"><span>{line.itemName.slice(0, 1)}</span><strong>{line.itemName}</strong></div></td><td className="right"><strong>{line.quantity.toLocaleString()}</strong> {line.unit}</td></tr>
          ))}</tbody>
        </table>
      )}
    </section>
  );
}

/** 메뉴·레시피 관리 */
export function MenusPage() {
  const menus = useAsync(() => menusApi.list(), []);
  const items = useAsync(() => itemsApi.list(), []);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [mode, setMode] = useState<'view' | 'edit' | 'new'>('view');
  const [category, setCategory] = useState('전체');

  const saved = (menu: Menu) => {
    menus.setData((list) => (list.some((entry) => entry.id === menu.id) ? list.map((entry) => (entry.id === menu.id ? menu : entry)) : [...list, menu]));
    setSelectedId(menu.id);
    setMode('view');
  };

  // 재료 목록 못 불러오면 편집 폼 못 띄움
  const editor = (menu: Menu | null) => items.error ? <section className="menu-detail-card"><ErrorState error={items.error} onRetry={items.reload} /></section>
    : !items.loaded ? <section className="menu-detail-card"><LoadingState /></section>
    : <MenuEditor key={menu?.id ?? 'new'} menu={menu} items={items.data ?? []} onCancel={() => setMode('view')} onSaved={saved} />;

  return (
    <div className="content menus-page">
      <PageHeading title="메뉴·레시피" description="메뉴별로 한 잔에 드는 재료 양을 관리하세요. 판매량 × 레시피로 재료 사용량을 계산해요."
        action={<button className="add-item-button" onClick={() => setMode('new')}><Icon name="plus" size={18} /> 메뉴 추가</button>} />
      <AsyncView state={menus} isEmpty={(list) => list.length === 0 && mode !== 'new'}
        empty={<section className="item-list-card"><EmptyState icon="coffee" title="등록된 메뉴가 없어요" description="메뉴와 레시피를 등록하면 판매 데이터로 재료 사용량을 계산할 수 있어요."
          action={<button type="button" onClick={() => setMode('new')}><Icon name="plus" size={16} /> 첫 메뉴 추가하기</button>} /></section>}>
        {(list) => {
          const categories = SHOW_CATEGORY ? ['전체', ...MENU_CATEGORIES] : [];
          const visible = category === '전체' ? list : list.filter((menu) => menu.category === category);
          const selected = list.find((menu) => menu.id === selectedId) ?? visible[0] ?? null;
          return (
            <div className="menus-layout">
              <section className="menu-list-card">
                {SHOW_CATEGORY && <div className="menu-tabs">{categories.map((value) => (
                  <button key={value} className={category === value ? 'active' : ''} onClick={() => setCategory(value)}>{value}<span>{value === '전체' ? list.length : list.filter((menu) => menu.category === value).length}</span></button>
                ))}</div>}
                {visible.length === 0 ? <EmptyState icon="coffee" title="이 분류엔 메뉴가 없어요" /> : (
                  <ul className="menu-list">{visible.map((menu) => (
                    <li key={menu.id}>
                      <button className={mode !== 'new' && selected?.id === menu.id ? 'active' : ''} onClick={() => { setSelectedId(menu.id); setMode('view'); }}>
                        <span className="menu-icon"><Icon name="coffee" size={18} /></span>
                        <span className="menu-name"><strong>{menu.name}</strong><small>{SHOW_CATEGORY && menu.category ? `${menu.category} · ` : ''}재료 {menu.recipe.length}개</small></span>
                        <span className="menu-price">{priceText(menu.price)}</span>
                      </button>
                    </li>
                  ))}</ul>
                )}
              </section>
              {mode === 'new' ? editor(null)
                : !selected ? <section className="menu-detail-card"><EmptyState icon="coffee" title="메뉴를 골라주세요" /></section>
                : mode === 'edit' ? editor(selected)
                : <MenuDetail key={selected.id} menu={selected} onEdit={() => { setSelectedId(selected.id); setMode('edit'); }}
                  onDeleted={(id) => { menus.setData((current) => current.filter((entry) => entry.id !== id)); setSelectedId(null); }} />}
            </div>
          );
        }}
      </AsyncView>
    </div>
  );
}
