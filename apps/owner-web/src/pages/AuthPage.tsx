import { useState, type FormEvent } from 'react';
import { authApi } from '../api';
import { Icon } from '../components/Icon';

type AuthMode = 'login' | 'signup';

/** 비밀번호 입력칸. 눈 아이콘으로 보였다 숨겼다 함 */
function PasswordField({ id, label, placeholder, autoComplete }: { id: string; label: string; placeholder: string; autoComplete: string }) {
  const [visible, setVisible] = useState(false);
  return (
    <label className="auth-field" htmlFor={id}>
      <span>{label}</span>
      <div className="password-wrap">
        <input id={id} name={id} type={visible ? 'text' : 'password'} placeholder={placeholder} autoComplete={autoComplete} required minLength={8} />
        <button type="button" aria-label={visible ? '비밀번호 숨기기' : '비밀번호 보기'} onClick={() => setVisible((current) => !current)}>
          <Icon name="eye" size={20} />
        </button>
      </div>
    </label>
  );
}

/** 로그인 · 회원가입. 성공하면 onSuccess 부름 (매장 있는지는 App에서 확인) */
export function AuthPage({ onSuccess }: { onSuccess: () => void }) {
  const [mode, setMode] = useState<AuthMode>('login');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const isSignup = mode === 'signup';

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get('email'));
    const password = String(form.get('password'));
    if (isSignup && password !== form.get('password-confirm')) {
      setError('비밀번호가 일치하지 않습니다. 다시 확인해주세요.');
      return;
    }
    setError('');
    setSubmitting(true);
    try {
      if (isSignup) await authApi.signup({ name: String(form.get('name')), email, password });
      else await authApi.login(email, password);
      onSuccess();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '로그인하지 못했어요.');
      setSubmitting(false);
    }
  };

  const switchMode = (next: AuthMode) => {
    setError('');
    setMode(next);
  };

  return (
    <main className="auth-page">
      <section className="auth-intro">
        <div className="auth-brand">
          <div className="brand-mark"><span /><span /><span /></div>
          <span>OrderFit</span>
        </div>
        <div className="intro-content">
          <div className="intro-badge"><Icon name="sparkle" size={16} /> 카페 사장님을 위한 AI 자동발주</div>
          <h1>AI가 내일 발주량을<br /><em>추천해드려요</em></h1>
          <p>판매 데이터와 재고를 분석해 꼭 필요한 만큼만 알려드려요.<br />복잡한 발주 업무는 오더핏에 맡기세요.</p>
          <div className="intro-points">
            <div><span><Icon name="check" size={18} /></span><p><strong>매일 아침 자동으로 준비되는 발주 초안</strong><small>AI가 예상 판매량을 분석해 준비해요</small></p></div>
            <div><span><Icon name="check" size={18} /></span><p><strong>한눈에 확인하는 재고 현황</strong><small>부족한 품목을 놓치지 않게 알려드려요</small></p></div>
            <div><span><Icon name="check" size={18} /></span><p><strong>낭비 없이 꼭 필요한 만큼만</strong><small>남아서 버리는 우유, 베이커리를 줄여드려요</small></p></div>
          </div>
        </div>
        <p className="auth-copyright">© {new Date().getFullYear()} OrderFit. 사장님의 든든한 발주 파트너</p>
      </section>

      <section className="auth-form-side">
        <div className={`auth-panel ${isSignup ? 'signup-panel' : ''}`}>
          {isSignup && <button className="auth-back" type="button" onClick={() => switchMode('login')}><Icon name="arrow" size={18} /> 로그인으로 돌아가기</button>}
          <div className="auth-title">
            <span className="mobile-auth-logo">OrderFit</span>
            <h2>{isSignup ? '오더핏 시작하기' : '다시 만나 반가워요'}</h2>
            <p>{isSignup ? '가입하고 내일부터 더 간편하게 발주하세요.' : '매장 관리를 계속하려면 로그인해주세요.'}</p>
          </div>

          {/* key로 모드 바뀔 때 입력값 초기화 */}
          <form key={mode} onSubmit={submit}>
            {isSignup && (
              <label className="auth-field" htmlFor="name">
                <span>이름</span>
                <input id="name" name="name" type="text" placeholder="사장님 성함을 입력해주세요" autoComplete="name" required />
              </label>
            )}
            <label className="auth-field" htmlFor="email">
              <span>이메일</span>
              <input id="email" name="email" type="email" placeholder="example@email.com" autoComplete="email" required />
            </label>
            <PasswordField id="password" label="비밀번호" placeholder={isSignup ? '8자 이상 입력해주세요' : '비밀번호를 입력해주세요'} autoComplete={isSignup ? 'new-password' : 'current-password'} />
            {isSignup && <PasswordField id="password-confirm" label="비밀번호 확인" placeholder="비밀번호를 한 번 더 입력해주세요" autoComplete="new-password" />}
            {/* 로그인 유지, 비번 찾기는 모양만 있음 */}
            {!isSignup && (
              <div className="auth-options">
                <label><input type="checkbox" /> <span>로그인 상태 유지</span></label>
                <button type="button">비밀번호를 잊으셨나요?</button>
              </div>
            )}
            {error && <p className="auth-error"><Icon name="alert" size={16} />{error}</p>}
            {isSignup && <p className="terms-copy">가입하면 오더핏의 <button type="button">이용약관</button> 및 <button type="button">개인정보 처리방침</button>에 동의하게 됩니다.</p>}
            <button className="auth-submit" type="submit" disabled={submitting}>{submitting ? '잠시만요...' : isSignup ? '회원가입하고 시작하기' : '로그인'}</button>
          </form>

          <div className="auth-switch">
            <span>{isSignup ? '이미 계정이 있으신가요?' : '아직 오더핏 계정이 없으신가요?'}</span>
            <button type="button" onClick={() => switchMode(isSignup ? 'login' : 'signup')}>{isSignup ? '로그인' : '회원가입'}</button>
          </div>
          {/* TODO: 고객센터 번호 예시임 */}
          {!isSignup && <div className="auth-help">로그인에 어려움이 있으신가요? <strong>고객센터 02-1234-5678</strong></div>}
        </div>
      </section>
    </main>
  );
}
