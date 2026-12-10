import { dashboardApi } from '../api';
import type { DashboardSummary, User } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatDate, formatManwon, formatNumber, formatShortDay, formatWeekday, formatWon, todayString } from '../utils/format';
import { Icon } from '../components/Icon';
import { StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';
import type { PageKey } from '../layouts/DashboardLayout';

/**
 * 그래프에 쓸 날들 (#123). 서버 weekly_sales = 최근 7일 (오래된 날 → 오늘, 판매 없는 날 0)
 * 오늘은 보통 판매 업로드 전이라 0 → 그대로 그리면 마지막에 뚝 떨어져 보여서, 오늘(마지막 날)이 0이면 빼고 어제까지 그림
 * 서버 날짜 기준(UTC/한국)에 상관없이 동작하게 날짜 비교 대신 "마지막 날"로 판단
 */
function salesTrend(sales: DashboardSummary['weeklySales']) {
  const sorted = [...sales].sort((a, b) => a.date.localeCompare(b.date));
  const last = sorted[sorted.length - 1];
  const todayEmpty = !!last && !(last.amount > 0);
  return { days: todayEmpty ? sorted.slice(0, -1) : sorted, todayEmpty };
}

/** 최근 판매 선 그래프. y축 범위는 데이터 보고 정함 */
function SalesLineChart({ sales }: { sales: DashboardSummary['weeklySales'] }) {
  const width = 700, height = 230, left = 52, right = 20, top = 30, bottom = 40;
  const values = sales.map((entry) => entry.amount);
  // 눈금 간격: 데이터 범위 보고 10만 / 20만 / 50만 중에 고름
  const range = Math.max(...values) - Math.min(...values);
  const step = range <= 300000 ? 100000 : range <= 800000 ? 200000 : 500000;
  const min = Math.max(0, Math.floor(Math.min(...values) / step) * step);
  const max = Math.max(min + step, Math.ceil(Math.max(...values) / step) * step);
  const ticks = Array.from({ length: (max - min) / step + 1 }, (_, index) => min + index * step);
  const x = (index: number) => left + (sales.length === 1 ? 0 : (index * (width - left - right)) / (sales.length - 1));
  const y = (value: number) => top + ((max - value) / (max - min)) * (height - top - bottom);
  const points = sales.map((entry, index) => `${x(index)},${y(entry.amount)}`).join(' ');
  const last = sales[sales.length - 1];
  return <div className="sales-chart-wrap"><svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`최근 ${sales.length}일 판매 금액 선 그래프`}>
    <defs><linearGradient id="salesArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#3b82e6" stopOpacity=".22" /><stop offset="100%" stopColor="#3b82e6" stopOpacity=".01" /></linearGradient></defs>
    {ticks.map((value) => <g key={value}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} stroke="#e9edf2" strokeDasharray="3 4" /><text x={left - 10} y={y(value) + 3} textAnchor="end">{formatManwon(value)}</text></g>)}
    <polygon points={`${left},${height - bottom} ${points} ${x(sales.length - 1)},${height - bottom}`} fill="url(#salesArea)" />
    <polyline points={points} fill="none" stroke="#2873da" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    {sales.map((entry, index) => <g key={entry.date}><circle cx={x(index)} cy={y(entry.amount)} r="7" fill="white" stroke="#2873da" strokeWidth="3" /><text x={x(index)} y={height - 17} textAnchor="middle">{formatShortDay(entry.date)}</text></g>)}
    <rect x={x(sales.length - 1) - 43} y={y(last.amount) - 37} width="86" height="25" rx="6" fill="#1f5fb8" />
    <text className="chart-value" x={x(sales.length - 1)} y={y(last.amount) - 21} textAnchor="middle">{formatManwon(last.amount)}원</text>
  </svg></div>;
}

/** 대시보드 홈 */
export function HomePage({ user, onNavigate }: { user: User | null; onNavigate: (page: PageKey) => void }) {
  const summary = useAsync(() => dashboardApi.summary(), []);
  const today = todayString();

  return <div className="content home-dashboard">
    <AsyncView state={summary}>
      {(data) => {
        const trend = salesTrend(data.weeklySales);
        const hasSales = trend.days.some((entry) => entry.amount > 0); // 7일 내내 0이면 빈 화면
        const salesTotal = trend.days.reduce((sum, entry) => sum + entry.amount, 0);
        return <>
          <section className="home-welcome">
            <div><p>{formatDate(today)} {formatWeekday(today)}</p><h1>안녕하세요, {user?.name ?? ''}님</h1><span>오늘 매장 운영에 필요한 내용을 한눈에 확인하세요.</span></div>
            {/* 날씨 카드는 MVP에서 숨김 (#27) */}
          </section>
          <section className="home-metrics">
            <article className="home-metric draft-metric">
              <div className="home-metric-top"><span className="home-metric-icon"><Icon name="draft" size={23} /></span>{(data.todayDraft || data.pendingDraftsCount > 0) && <StatusBadge tone="warning">대기 중</StatusBadge>}</div>
              <p>오늘의 발주 초안</p>
              {data.todayDraft
                ? <div className="home-metric-value"><strong>{data.todayDraft.itemCount}</strong><small>개 품목</small>{data.todayDraft.amount !== null && <span>예상 {formatWon(data.todayDraft.amount)}원</span>}</div>
                : data.pendingDraftsCount > 0
                  ? <div className="home-metric-value"><strong>{data.pendingDraftsCount}</strong><small>건 확인 필요</small></div>
                  : <div className="home-metric-value"><strong>-</strong><small>확인할 초안 없음</small></div>}
              <button onClick={() => onNavigate('drafts')}>{data.todayDraft || data.pendingDraftsCount > 0 ? '확인하러 가기' : '초안 목록 보기'} <Icon name="arrow" size={16} /></button>
            </article>
            <article className="home-metric shortage-metric">
              <div className="home-metric-top"><span className="home-metric-icon"><Icon name="alert" size={23} /></span>{data.lowStockCount > 0 && <small>확인 필요</small>}</div>
              <p>재고 부족 품목</p>
              <div className="home-metric-value"><strong>{data.lowStockCount}</strong><small>개</small><span>안전재고 미만</span></div>
              <button onClick={() => onNavigate('inventory')}>재고 확인하기 <Icon name="chevron" size={15} /></button>
            </article>
            <article className="home-metric weekly-cost-metric">
              <div className="home-metric-top"><span className="home-metric-icon"><Icon name="history" size={23} /></span>{data.weeklyOrderChangeRate !== null && <small className="cost-change">지난주보다 {Math.abs(data.weeklyOrderChangeRate)}% {data.weeklyOrderChangeRate < 0 ? '절감' : '증가'}</small>}</div>
              <p>이번 주 발주 금액</p>
              <div className="home-metric-value"><strong>{formatWon(data.weeklyOrderAmount)}</strong>{data.weeklyOrderAmount !== null && <small>원</small>}</div>
              <button onClick={() => onNavigate('orders')}>발주 내역 보기 <Icon name="chevron" size={15} /></button>
            </article>
          </section>
          <section className="home-main-grid">
            <article className="home-section-card shortage-list-card">
              <div className="home-card-heading"><div><h2>재고 부족 품목</h2><p>안전재고보다 적게 남은 품목이에요.</p></div><button onClick={() => onNavigate('inventory')}>전체 보기 <Icon name="chevron" size={15} /></button></div>
              {data.shortages.length === 0 ? <EmptyState icon="check" title="부족한 품목이 없어요" description="안전재고보다 적게 남은 품목이 생기면 여기에 보여요." action={<button type="button" onClick={() => onNavigate('inventory')}>재고 보기</button>} /> : <>
                <div className="home-shortage-list">
                  {data.shortages.map((item) => <div key={item.itemId}>
                    <span className="shortage-item-icon">{item.name.slice(0, 1)}</span>
                    <div className="shortage-item-name"><strong>{item.name}</strong><small>{item.detail}</small></div>
                    <div className="shortage-level"><span><small>현재 {formatNumber(item.stock)}{item.unit}</small><b>안전재고 {formatNumber(item.safetyStock)}{item.unit}</b></span><div><i style={{ width: `${item.safetyStock > 0 ? Math.min(100, (item.stock / item.safetyStock) * 100) : 0}%` }} /></div></div>
                    <StatusBadge tone="warning">부족</StatusBadge>
                  </div>)}
                </div>
                {data.todayDraft && <div className="shortage-tip"><Icon name="sparkle" size={17} /><p><strong>오늘 발주 초안에 반영했어요</strong><span>AI가 부족한 재고를 반영해 추천 수량을 계산했습니다.</span></p></div>}
              </>}
            </article>
            <article className="home-section-card sales-trend-card">
              <div className="home-card-heading"><div><h2>{hasSales ? `최근 ${trend.days.length}일 판매 추이` : '최근 7일 판매 추이'}</h2><p>{!hasSales ? '올린 판매 데이터 기준이에요.' : trend.todayEmpty ? '오늘 판매는 아직 올리기 전이라 어제까지 보여드려요.' : '일별 총 판매 금액을 보여드려요.'}</p></div>{hasSales && <div className="sales-trend-total"><span>{trend.days.length}일 총 판매</span><strong>{formatNumber(Math.round(salesTotal / 10000))}<small>만원</small></strong></div>}</div>
              {hasSales
                ? <><div className="trend-summary"><span><i /> 일별 판매 금액</span></div><SalesLineChart sales={trend.days} /></>
                : <EmptyState icon="upload" title="최근 7일 판매 데이터가 없어요" description="판매 데이터를 올리면 일별 판매 추이 그래프가 보여요." action={<button type="button" onClick={() => onNavigate('sales')}>판매 데이터 올리기</button>} />}
            </article>
          </section>
          <section className="home-footer-note"><Icon name="sparkle" size={18} /><div><strong>매일 오전 6시에 AI가 오늘 발주 초안을 만들어요</strong><p>판매 데이터와 재고를 꾸준히 등록할수록 추천이 더 정확해집니다.</p></div><button onClick={() => onNavigate('sales')}>판매 데이터 업로드 <Icon name="chevron" size={15} /></button></section>
        </>;
      }}
    </AsyncView>
  </div>;
}
