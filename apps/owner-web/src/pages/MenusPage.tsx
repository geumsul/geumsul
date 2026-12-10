import { useState, type FormEvent } from 'react';
import { itemsApi, menuAliasesApi, menusApi } from '../api';
import type { Item, Menu, MenuAlias, MenuInput } from '../types';
import { useAsync } from '../hooks/useAsync';
import { MENU_CATEGORIES } from '../constants';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { AsyncView, EmptyState, ErrorState, LoadingState } from '../components/StateView';
import './MenusPage.css';

const priceText = (price: number | null) => (price === null ? '-' : `${price.toLocaleString()}원`);

/**
 * 분류 탭 (#102): 고정값 대신 불러온 메뉴의 category 로 만듦
 * ALL = 전체, UNCATEGORIZED = 분류가 빈 메뉴 모음 (실제 분류 이름과 안 겹치게 따로 키를 둠)
 */
const ALL = '__all';
const UNCATEGORIZED = '__none';
const MENU_CATEGORY_MAX = 50; // 서버 분류 최대 길이

/** 메뉴들의 분류 (처음 나온 순서, 중복 제거, 빈 값 제외) */
const categoriesOf = (list: Menu[]) => [...new Set(list.map((menu) => menu.category.trim()).filter(Boolean))];
/** 메뉴가 그 탭에 들어가는지 */
const inTab = (menu: Menu, tab: string) => tab === ALL || (tab === UNCATEGORIZED ? !menu.category.trim() : menu.category.trim() === tab);
/** 메뉴가 들어갈 탭 키 */
const tabOf = (menu: Menu) => menu.category.trim() || UNCATEGORIZED;

type RecipeRow = { key: number; itemId: number | ''; quantity: string };

let rowKey = 0; // 레시피 줄 구분용 key
const newRow = (itemId: number | '' = '', quantity = ''): RecipeRow => ({ key: ++rowKey, itemId, quantity });

/** 메뉴 추가·수정 폼. menu 없으면 새로 추가 */
function MenuEditor({ menu, items, categories, defaultCategory, onCancel, onSaved }: {
  menu: Menu | null;
  items: Item[];
  categories: string[]; // 분류 자동완성 제안 (기존 분류, 메뉴가 없으면 기본 제안값)
  defaultCategory: string; // 새 메뉴일 때 미리 채울 분류 (지금 보고 있는 탭)
  onCancel: () => void;
  onSaved: (menu: Menu) => void;
}) {
  const [name, setName] = useState(menu?.name ?? '');
  // 분류는 자유 입력 (서버 #57). 비우면 미분류. 예전처럼 빈 분류를 '커피'로 바꿔 저장하지 않음
  const [category, setCategory] = useState(menu ? menu.category : defaultCategory);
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
      category: category.trim(),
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
          {/* 기존 분류에서 고르거나 새 분류를 직접 입력 (datalist). 비우면 미분류 */}
          <label className="panel-field"><span>분류 <em>선택</em></span>
            <input value={category} onChange={(event) => setCategory(event.target.value)} list="menu-category-options" maxLength={MENU_CATEGORY_MAX} placeholder="예: 음료 (비우면 미분류)" autoComplete="off" />
            <datalist id="menu-category-options">{categories.map((value) => <option key={value} value={value} />)}</datalist>
          </label>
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

/** 이 메뉴에 연결된 POS 메뉴 이름(별칭) 목록 + 삭제 (#174). 별칭은 판매 업로드의 '메뉴 이름 연결'에서 생김 */
function MenuAliasList({ menuId }: { menuId: number }) {
  const aliases = useAsync(() => menuAliasesApi.list(menuId), [menuId]);
  const [removing, setRemoving] = useState<number | null>(null);
  const [error, setError] = useState('');

  const remove = async (alias: MenuAlias) => {
    setRemoving(alias.id);
    setError('');
    try {
      await menuAliasesApi.remove(alias.id);
      aliases.setData((list) => list.filter((entry) => entry.id !== alias.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '삭제하지 못했어요.');
    } finally {
      setRemoving(null);
    }
  };

  return (
    <div className="menu-alias-section">
      <div className="menu-alias-title"><strong>POS 메뉴 이름 (별칭)</strong><span>판매 파일에 이 이름이 있으면 이 메뉴로 저장해요.</span></div>
      {aliases.error ? <p className="form-error"><Icon name="alert" size={16} />별칭을 불러오지 못했어요.</p>
        : !aliases.loaded ? <p className="menu-alias-empty">불러오는 중...</p>
        : (aliases.data ?? []).length === 0 ? <p className="menu-alias-empty">연결된 이름이 없어요. 판매 업로드에서 못 찾은 메뉴 이름을 연결하면 여기에 보여요.</p>
        : <ul className="menu-alias-list">{(aliases.data ?? []).map((alias) => (
            <li key={alias.id}>
              <span>{alias.alias}</span>
              <button type="button" aria-label={`${alias.alias} 별칭 삭제`} disabled={removing === alias.id} onClick={() => void remove(alias)}><Icon name="trash" size={14} /></button>
            </li>
          ))}</ul>}
      {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
    </div>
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
        <div>{menu.category && <span className="category-badge">{menu.category}</span>}<h2>{menu.name}</h2><p>판매가 {priceText(menu.price)} · 재료 {menu.recipe.length}개</p></div>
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
      <MenuAliasList menuId={menu.id} />
    </section>
  );
}

/** 메뉴·레시피 관리 */
export function MenusPage() {
  const menus = useAsync(() => menusApi.list(), []);
  const items = useAsync(() => itemsApi.list(), []);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [mode, setMode] = useState<'view' | 'edit' | 'new'>('view');
  const [tab, setTab] = useState(ALL);

  const saved = (menu: Menu) => {
    menus.setData((list) => (list.some((entry) => entry.id === menu.id) ? list.map((entry) => (entry.id === menu.id ? menu : entry)) : [...list, menu]));
    setSelectedId(menu.id);
    setMode('view');
    // 다른 분류 탭을 보고 있었으면 저장한 메뉴의 분류 탭으로 옮김 (새 분류면 탭이 바로 생김)
    if (tab !== ALL && !inTab(menu, tab)) setTab(tabOf(menu));
  };

  // 지금 메뉴들의 분류 (탭·분류 입력 제안에 씀). 메뉴가 없으면 기본 제안값
  const knownCategories = categoriesOf(menus.data ?? []);
  const suggestions = knownCategories.length ? knownCategories : MENU_CATEGORIES;

  // 재료 목록 못 불러오면 편집 폼 못 띄움
  const editor = (menu: Menu | null) => items.error ? <section className="menu-detail-card"><ErrorState error={items.error} onRetry={items.reload} /></section>
    : !items.loaded ? <section className="menu-detail-card"><LoadingState /></section>
    : <MenuEditor key={menu?.id ?? 'new'} menu={menu} items={items.data ?? []} categories={suggestions}
        defaultCategory={tab !== ALL && tab !== UNCATEGORIZED ? tab : ''} onCancel={() => setMode('view')} onSaved={saved} />;

  return (
    <div className="content menus-page">
      <PageHeading title="메뉴·레시피" description="메뉴별로 한 잔에 드는 재료 양을 관리하세요. 판매량 × 레시피로 재료 사용량을 계산해요."
        action={<button className="add-item-button" onClick={() => setMode('new')}><Icon name="plus" size={18} /> 메뉴 추가</button>} />
      <AsyncView state={menus} isEmpty={(list) => list.length === 0 && mode !== 'new'}
        empty={<section className="item-list-card"><EmptyState icon="coffee" title="등록된 메뉴가 없어요" description="메뉴와 레시피를 등록하면 판매 데이터로 재료 사용량을 계산할 수 있어요."
          action={<button type="button" onClick={() => setMode('new')}><Icon name="plus" size={16} /> 첫 메뉴 추가하기</button>} /></section>}>
        {(list) => {
          const hasUncategorized = list.some((menu) => !menu.category.trim());
          const tabs = [ALL, ...categoriesOf(list), ...(hasUncategorized ? [UNCATEGORIZED] : [])];
          // 고르던 분류가 사라지면(마지막 메뉴 삭제·분류 변경) 전체로
          const activeTab = tabs.includes(tab) ? tab : ALL;
          const labelOf = (value: string) => (value === ALL ? '전체' : value === UNCATEGORIZED ? '미분류' : value);
          const visible = list.filter((menu) => inTab(menu, activeTab));
          // 상세는 지금 탭 안에서 고름 (탭을 바꾸면 그 탭 첫 메뉴)
          const selected = visible.find((menu) => menu.id === selectedId) ?? visible[0] ?? null;
          return (
            <div className="menus-layout">
              <section className="menu-list-card">
                {/* 분류가 많으면 다음 줄로 넘김 (index.css는 #95와 겹쳐서 여기서만 지정) */}
                <div className="menu-tabs" style={{ flexWrap: 'wrap' }}>{tabs.map((value) => (
                  <button key={value} style={{ whiteSpace: 'nowrap' }} className={activeTab === value ? 'active' : ''} onClick={() => setTab(value)}>{labelOf(value)}<span>{list.filter((menu) => inTab(menu, value)).length}</span></button>
                ))}</div>
                {visible.length === 0 ? <EmptyState icon="coffee" title="이 분류엔 메뉴가 없어요" /> : (
                  <ul className="menu-list">{visible.map((menu) => (
                    <li key={menu.id}>
                      <button className={mode !== 'new' && selected?.id === menu.id ? 'active' : ''} onClick={() => { setSelectedId(menu.id); setMode('view'); }}>
                        <span className="menu-icon"><Icon name="coffee" size={18} /></span>
                        <span className="menu-name"><strong>{menu.name}</strong><small>{menu.category ? `${menu.category} · ` : ''}재료 {menu.recipe.length}개</small></span>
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
