import { useState } from 'react';
import { USE_MOCK, mockScenario, type MockScenario } from '../api';

const OPTIONS: { value: MockScenario; label: string }[] = [
  { value: 'normal', label: '정상' },
  { value: 'empty', label: '빈 데이터' },
  { value: 'error', label: '에러' },
  { value: 'slow', label: '느리게' },
];

const HIDDEN_KEY = 'orderfit.mockSwitcherHidden';

/**
 * mock 모드일 때만 왼쪽 아래에 뜨는 상태 바꾸기 버튼
 * 누르면 주소에 ?mock=... 붙여서 새로고침함 (로그인은 유지됨). 시연할 땐 접어두면 됨
 */
export function MockSwitcher() {
  const [hidden, setHidden] = useState(() => {
    try { return sessionStorage.getItem(HIDDEN_KEY) === '1'; } catch { return false; }
  });
  if (!USE_MOCK) return null;

  const toggle = (next: boolean) => {
    setHidden(next);
    try { sessionStorage.setItem(HIDDEN_KEY, next ? '1' : '0'); } catch { /* 무시 */ }
  };
  const change = (value: MockScenario) => {
    const url = new URL(window.location.href);
    if (value === 'normal') url.searchParams.delete('mock');
    else url.searchParams.set('mock', value);
    window.location.href = url.toString();
  };

  const current = mockScenario();
  if (hidden) return <button className="mock-switcher mock-switcher-pill" onClick={() => toggle(false)} title="mock 상태 바꾸기 열기">MOCK</button>;
  return (
    <div className="mock-switcher" aria-label="mock 상태 바꾸기">
      <strong>MOCK</strong>
      {OPTIONS.map((option) => (
        <button key={option.value} className={current === option.value ? 'active' : ''} onClick={() => change(option.value)}>{option.label}</button>
      ))}
      <button className="mock-switcher-close" onClick={() => toggle(true)} aria-label="접기">×</button>
    </div>
  );
}
