import { useState, type FormEvent } from 'react';
import { suppliersApi } from '../api';
import type { Supplier } from '../types';
import { Icon } from './Icon';

/**
 * 거래처 추가·수정 모달. 거래처 화면이랑 품목 추가 폼("+ 새 거래처 추가")에서 같이 씀
 * supplier 없으면 새로 추가. 저장되면 onSaved로 저장된 거래처 넘겨줌
 * 서버는 같은 이름을 안 막아서 여기서 막음 (품목에서 거래처 고를 때 헷갈리지 않게)
 */
export function SupplierModal({ supplier, existing, onClose, onSaved }: {
  supplier: Supplier | null;
  existing: Supplier[]; // 이름 중복 확인용 (지금 등록된 거래처)
  onClose: () => void;
  onSaved: (supplier: Supplier) => void;
}) {
  const [name, setName] = useState(supplier?.name ?? '');
  const [contactInfo, setContactInfo] = useState(supplier?.contactInfo ?? '');
  const [orderDeadline, setOrderDeadline] = useState(supplier?.orderDeadline ?? '');
  const [minOrderQuantity, setMinOrderQuantity] = useState(String(supplier?.minOrderQuantity ?? 1));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const title = supplier ? '거래처 수정' : '새 거래처 추가';

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    event.stopPropagation(); // 품목 폼 안에서 열렸을 때 품목 폼까지 제출되지 않게
    const trimmed = name.trim();
    if (!trimmed) return setError('거래처 이름을 입력해주세요.');
    if (existing.some((entry) => entry.id !== supplier?.id && entry.name.trim() === trimmed)) return setError('같은 이름의 거래처가 이미 있어요. 다른 이름으로 구분해주세요.');
    if (!(Number(minOrderQuantity) >= 1)) return setError('최소 주문 수량은 1 이상이어야 해요.');
    const input = { name: trimmed, contactInfo: contactInfo.trim() || null, orderDeadline: orderDeadline || null, minOrderQuantity: Number(minOrderQuantity) };
    setSaving(true);
    setError('');
    try {
      onSaved(supplier ? await suppliersApi.update(supplier.id, input) : await suppliersApi.create(input));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '저장하지 못했어요.');
      setSaving(false);
    }
  };

  return (
    <div className="inventory-modal-layer" role="presentation">
      <button type="button" className="inventory-modal-backdrop" aria-label="모달 닫기" onClick={onClose} />
      <section className="inventory-modal supplier-modal" role="dialog" aria-modal="true" aria-labelledby="supplier-modal-title">
        <div className="inventory-modal-header">
          <div className="modal-icon"><Icon name="truck" size={22} /></div>
          <div><h2 id="supplier-modal-title">{title}</h2><p>재료를 주문하는 곳의 정보를 입력해주세요.</p></div>
          <button type="button" aria-label="닫기" onClick={onClose}><Icon name="close" size={20} /></button>
        </div>
        <form onSubmit={submit}>
          <label className="modal-field">
            <span>거래처 이름 <em>필수</em></span>
            <input className="modal-input" value={name} onChange={(event) => setName(event.target.value)} placeholder="예: 서울우유대리점" maxLength={100} required autoFocus />
          </label>
          <label className="modal-field">
            <span>연락처 <em>선택</em></span>
            <input className="modal-input" value={contactInfo} onChange={(event) => setContactInfo(event.target.value)} placeholder="예: 010-1234-5678" maxLength={100} />
          </label>
          <div className="supplier-modal-row">
            <label className="modal-field">
              <span>주문 마감 시각 <em>선택</em></span>
              <input className="modal-input" type="time" value={orderDeadline} onChange={(event) => setOrderDeadline(event.target.value)} />
              <small>이 시각 전에 주문해야 다음 날 받아요.</small>
            </label>
            <label className="modal-field">
              <span>최소 주문 수량 <em>필수</em></span>
              <input className="modal-input" type="number" min="1" step="any" value={minOrderQuantity} onChange={(event) => setMinOrderQuantity(event.target.value)} required />
              <small>기본값 1</small>
            </label>
          </div>
          {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
          <div className="inventory-modal-actions"><button type="button" onClick={onClose}>취소</button><button type="submit" disabled={saving}>{saving ? '저장 중...' : supplier ? '변경 내용 저장' : '거래처 추가하기'}</button></div>
        </form>
      </section>
    </div>
  );
}
