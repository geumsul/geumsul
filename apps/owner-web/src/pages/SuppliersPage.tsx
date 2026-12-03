import { useState } from 'react';
import { itemsApi, suppliersApi } from '../api';
import type { Supplier } from '../types';
import { useAsync } from '../hooks/useAsync';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SupplierModal } from '../components/SupplierModal';
import { AsyncView, EmptyState } from '../components/StateView';

/** 거래처 삭제 확인. 그 거래처 쓰는 품목이 몇 개 미지정이 되는지 알려줌 */
function DeleteSupplierModal({ supplier, usedBy, onClose, onDeleted }: { supplier: Supplier; usedBy: string[]; onClose: () => void; onDeleted: (id: number) => void }) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');

  const remove = async () => {
    setDeleting(true);
    setError('');
    try {
      await suppliersApi.remove(supplier.id);
      onDeleted(supplier.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '삭제하지 못했어요.');
      setDeleting(false);
    }
  };

  return (
    <div className="inventory-modal-layer" role="presentation">
      <button type="button" className="inventory-modal-backdrop" aria-label="모달 닫기" onClick={onClose} />
      <section className="inventory-modal" role="alertdialog" aria-modal="true" aria-labelledby="supplier-delete-title">
        <div className="inventory-modal-header">
          <div className="modal-icon danger"><Icon name="trash" size={22} /></div>
          <div><h2 id="supplier-delete-title">거래처 삭제</h2><p>'{supplier.name}' 거래처를 삭제할까요?</p></div>
          <button type="button" aria-label="닫기" onClick={onClose}><Icon name="close" size={20} /></button>
        </div>
        <div className="supplier-delete-body">
          {usedBy.length > 0
            ? <div className="stock-preview dispose-preview"><span>이 거래처를 쓰는 품목 <b>{usedBy.length}개</b>는 <b>거래처 미지정</b>이 돼요.<br /><small>{usedBy.slice(0, 5).join(', ')}{usedBy.length > 5 ? ` 외 ${usedBy.length - 5}개` : ''}</small></span></div>
            : <p className="supplier-delete-note">이 거래처를 쓰는 품목은 없어요.</p>}
          <p className="supplier-delete-note">품목은 지워지지 않아요. 나중에 품목 관리에서 다른 거래처를 지정하면 돼요.</p>
          {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
          <div className="inventory-modal-actions"><button type="button" onClick={onClose}>취소</button><button type="button" className="dispose-submit" disabled={deleting} onClick={() => void remove()}>{deleting ? '삭제 중...' : '삭제하기'}</button></div>
        </div>
      </section>
    </div>
  );
}

/** 거래처 관리 (목록·추가·수정·삭제) */
export function SuppliersPage() {
  const suppliers = useAsync(() => suppliersApi.list(), []);
  // 거래처별 품목 수 (삭제 안내, 목록 표시용). 못 불러와도 거래처 관리는 되게 따로 받음
  const items = useAsync(() => itemsApi.list(), []);
  const [search, setSearch] = useState('');
  // undefined: 닫힘 / null: 새 거래처 / Supplier: 그 거래처 수정
  const [editing, setEditing] = useState<Supplier | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<Supplier | null>(null);

  const itemsOf = (id: number) => (items.data ?? []).filter((item) => item.supplierId === id).map((item) => item.name);

  const saved = (supplier: Supplier) => {
    suppliers.setData((list) => (list.some((entry) => entry.id === supplier.id) ? list.map((entry) => (entry.id === supplier.id ? supplier : entry)) : [...list, supplier]));
    if (!suppliers.data) suppliers.reload();
    setEditing(undefined);
  };

  const deleted = (id: number) => {
    suppliers.setData((list) => list.filter((entry) => entry.id !== id));
    items.reload(); // 품목들 거래처가 미지정으로 바뀜
    setDeleting(null);
  };

  return (
    <div className="content item-management suppliers-page">
      <PageHeading title="거래처" description="재료를 주문하는 곳을 관리하세요. 품목마다 거래처를 지정하면 발주를 거래처별로 보낼 수 있어요."
        action={<button className="add-item-button" onClick={() => setEditing(null)}><Icon name="plus" size={18} /> 거래처 추가</button>} />
      <section className="item-list-card">
        <AsyncView state={suppliers} isEmpty={(list) => list.length === 0}
          empty={<EmptyState icon="truck" title="등록된 거래처가 없어요" description="원두, 우유, 컵을 주문하는 곳을 먼저 등록해두면 품목을 추가할 때 바로 고를 수 있어요."
            action={<button type="button" onClick={() => setEditing(null)}><Icon name="plus" size={16} /> 첫 거래처 추가하기</button>} />}>
          {(list) => {
            const keyword = search.trim().toLowerCase();
            const filtered = list.filter((supplier) => [supplier.name, supplier.contactInfo ?? ''].some((value) => value.toLowerCase().includes(keyword)));
            const unassigned = (items.data ?? []).filter((item) => item.supplierId === null).length;
            return <>
              <div className="item-toolbar">
                <div><h2>등록 거래처</h2><span>총 {list.length}곳</span>{unassigned > 0 && <em className="unassigned-chip">거래처 미지정 품목 {unassigned}개</em>}</div>
                <label className="item-search"><Icon name="search" size={19} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="거래처 이름, 연락처 검색" />{search && <button onClick={() => setSearch('')} aria-label="검색어 지우기"><Icon name="close" size={15} /></button>}</label>
              </div>
              <div className="items-table-wrap">
                <table className="items-table suppliers-table">
                  <thead><tr><th>거래처 이름</th><th>연락처</th><th>주문 마감</th><th className="right">최소 주문 수량</th><th className="right">사용 품목</th><th aria-label="관리" /></tr></thead>
                  <tbody>
                    {filtered.map((supplier) => (
                      <tr key={supplier.id}>
                        <td><div className="managed-name"><span>{supplier.name.slice(0, 1)}</span><strong>{supplier.name}</strong></div></td>
                        <td>{supplier.contactInfo || '-'}</td>
                        <td>{supplier.orderDeadline ? `${supplier.orderDeadline}까지` : '-'}</td>
                        <td className="right">{supplier.minOrderQuantity.toLocaleString()}</td>
                        <td className="right">{items.data ? `${itemsOf(supplier.id).length}개` : '-'}</td>
                        <td><div className="inventory-actions"><button onClick={() => setEditing(supplier)}>수정</button><button onClick={() => setDeleting(supplier)}>삭제</button></div></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {filtered.length === 0 && <EmptyState icon="search" title="검색 결과가 없어요" description="다른 검색어로 다시 찾아보세요." />}
              </div>
            </>;
          }}
        </AsyncView>
      </section>
      {editing !== undefined && <SupplierModal supplier={editing} existing={suppliers.data ?? []} onClose={() => setEditing(undefined)} onSaved={saved} />}
      {deleting && <DeleteSupplierModal supplier={deleting} usedBy={itemsOf(deleting.id)} onClose={() => setDeleting(null)} onDeleted={deleted} />}
    </div>
  );
}
