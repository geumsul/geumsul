import { useState, type FormEvent, type ReactNode } from 'react';
import { storesApi } from '../api';
import type { Store } from '../types';
import { BUSINESS_TYPES } from '../constants';
import { Icon } from '../components/Icon';

/** 매장 등록 화면 공통 틀 (로고 + 진행 단계) */
function OnboardingShell({ step, children }: { step: 1 | 2; children: ReactNode }) {
  return (
    <main className="onboarding-page">
      <header className="onboarding-header">
        <div className="onboarding-logo"><div className="brand-mark"><span /><span /><span /></div><b>OrderFit</b></div>
        <button>도움이 필요하신가요? <strong>고객센터</strong></button>
      </header>
      <section className="onboarding-shell">
        <div className="onboarding-progress">
          <span>매장 등록</span><strong>{step} / 2</strong>
          <div><i className={step === 1 ? 'active' : 'complete'} /><i className={step === 2 ? 'active' : ''} /></div>
        </div>
        {children}
      </section>
    </main>
  );
}

/** 매장 등록 (1단계 입력 → 2단계 완료) */
export function OnboardingPage({ onComplete }: { onComplete: (store: Store) => void }) {
  const [created, setCreated] = useState<Store | null>(null);
  const [name, setName] = useState('');
  const [businessType, setBusinessType] = useState(BUSINESS_TYPES[0]);
  const [address, setAddress] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      setCreated(created ? await storesApi.update({ name, businessType, address }) : await storesApi.create({ name, businessType, address }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '매장을 등록하지 못했어요.');
    } finally {
      setSaving(false);
    }
  };

  if (created && !saving) {
    return (
      <OnboardingShell step={2}>
        <div className="completion-card">
          <div className="completion-check"><Icon name="check" size={34} /></div>
          <p className="eyebrow">매장 등록 완료</p>
          <h1>오더핏을 시작할 준비가 됐어요</h1>
          <p><strong>{created.name}</strong>의 기본 정보가 등록되었습니다.<br />이제 품목과 판매 데이터를 등록하면 AI가 발주량을 추천해드려요.</p>
          <div className="registered-store">
            <span className="registered-icon"><Icon name="home" size={22} /></span>
            <div><small>등록된 매장</small><strong>{created.name}</strong><p>{created.businessType} · {created.address}</p></div>
          </div>
          <button className="onboarding-submit" onClick={() => onComplete(created)}>오더핏 시작하기 <Icon name="arrow" size={19} /></button>
          <button className="edit-store" onClick={() => setCreated(null)}>매장 정보 다시 수정하기</button>
        </div>
      </OnboardingShell>
    );
  }

  return (
    <OnboardingShell step={1}>
      <div className="onboarding-title">
        <div className="store-icon"><Icon name="home" size={26} /></div>
        <h1>운영 중인 매장을 알려주세요</h1>
        <p>정확한 발주 추천을 위해 기본 매장 정보가 필요해요.</p>
      </div>
      <form className="store-form" onSubmit={submit}>
        <label className="onboarding-field" htmlFor="store-name">
          <span>매장명 <em>필수</em></span>
          <input id="store-name" value={name} onChange={(event) => setName(event.target.value)} placeholder="예: 맛있는 한상 본점" required />
          <small>사업자등록증에 등록된 상호명 또는 매장명을 입력해주세요.</small>
        </label>
        <fieldset className="business-field">
          <legend>업종 <em>필수</em></legend>
          <div className="business-options">
            {BUSINESS_TYPES.map((type) => (
              <button type="button" key={type} className={businessType === type ? 'selected' : ''} onClick={() => setBusinessType(type)}>
                {businessType === type && <Icon name="check" size={15} />}{type}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="onboarding-field" htmlFor="store-address">
          <span>매장 주소 <em>필수</em></span>
          <div className="address-input">
            <input id="store-address" value={address} onChange={(event) => setAddress(event.target.value)} placeholder="주소 검색을 눌러주세요" required />
            {/* TODO: 가짜 주소 검색임. 카카오 우편번호 붙이기 */}
            <button type="button" onClick={() => setAddress('서울특별시 마포구 월드컵북로 21')}>주소 검색</button>
          </div>
          {address && <div className="address-selected"><Icon name="check" size={15} /> 주소가 입력되었습니다.</div>}
        </label>
        <div className="onboarding-notice">
          <Icon name="sparkle" size={19} />
          <p><strong>입력한 정보는 이렇게 활용돼요</strong><span>업종과 지역별 판매 패턴을 분석해 우리 매장에 더 정확한 발주량을 추천합니다.</span></p>
        </div>
        {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
        <button className="onboarding-submit" type="submit" disabled={saving}>{saving ? '등록 중...' : '다음 단계로'} <Icon name="arrow" size={19} /></button>
      </form>
    </OnboardingShell>
  );
}
