import { useState, type FormEvent } from 'react';
import { storesApi } from '../api';
import type { Store } from '../types';
import { useAsync } from '../hooks/useAsync';
import { BUSINESS_TYPES } from '../constants';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { AsyncView, EmptyState } from '../components/StateView';

/** 매장 정보 수정 폼 */
function StoreForm({ store, onSaved }: { store: Store; onSaved: (store: Store) => void }) {
  const [name, setName] = useState(store.name);
  const [businessType, setBusinessType] = useState(store.businessType);
  const [address, setAddress] = useState(store.address);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      onSaved(await storesApi.update({ name, businessType, address }));
      setSaved(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '저장하지 못했어요.');
    } finally {
      setSaving(false);
    }
  };

  return <>
    {saved && <div className="receipt-success"><Icon name="check" size={18} /><span>매장 정보가 저장됐어요.</span><button onClick={() => setSaved(false)} aria-label="안내 닫기"><Icon name="close" size={15} /></button></div>}
    <form className="store-form" onSubmit={submit} onChange={() => setSaved(false)}>
      <label className="onboarding-field" htmlFor="settings-store-name">
        <span>매장명 <em>필수</em></span>
        <input id="settings-store-name" value={name} onChange={(event) => setName(event.target.value)} required />
      </label>
      <fieldset className="business-field">
        <legend>업종 <em>필수</em></legend>
        <div className="business-options">
          {BUSINESS_TYPES.map((type) => (
            <button type="button" key={type} className={businessType === type ? 'selected' : ''} onClick={() => { setBusinessType(type); setSaved(false); }}>
              {businessType === type && <Icon name="check" size={15} />}{type}
            </button>
          ))}
        </div>
      </fieldset>
      <label className="onboarding-field" htmlFor="settings-address">
        <span>매장 주소 <em>필수</em></span>
        <div className="address-input">
          <input id="settings-address" value={address} readOnly required />
          {/* TODO: 주소 검색 붙이기 (react-daum-postcode) */}
          <button type="button" onClick={() => { setAddress('서울특별시 마포구 양화로 45'); setSaved(false); }}>주소 검색</button>
        </div>
        <small>주소를 바꾸면 날씨·상권 데이터도 새 주소 기준으로 다시 반영돼요.</small>
      </label>
      {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
      <div className="settings-actions"><button className="onboarding-submit" type="submit" disabled={saving}>{saving ? '저장 중...' : '변경 내용 저장'}</button></div>
    </form>
  </>;
}

/** 매장 설정. 매장이 없으면 매장 등록 화면으로 보내는 버튼 보여줌 */
export function StoreSettingsPage({ onStoreChange, onRegisterStore }: { onStoreChange: (store: Store) => void; onRegisterStore: () => void }) {
  const store = useAsync(() => storesApi.getMine(), []);
  return (
    <div className="content store-settings">
      <PageHeading title="매장 설정" description="매장 기본 정보를 확인하고 수정하세요." />
      <AsyncView state={store} isEmpty={(value) => value === null}
        empty={<EmptyState icon="home" title="등록된 매장이 없어요" description="매장을 등록해야 발주 추천을 받을 수 있어요."
          action={<button type="button" onClick={onRegisterStore}><Icon name="plus" size={16} /> 매장 등록하기</button>} />}>
        {(value) => value && <StoreForm store={value} onSaved={onStoreChange} />}
      </AsyncView>
    </div>
  );
}
