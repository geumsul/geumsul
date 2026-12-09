import { useState, type PointerEvent } from 'react';
import { modelVersionsApi } from '../api';
import type { BacktestPoint, ModelVersion } from '../types';
import { useAsync } from '../hooks/useAsync';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { AsyncView, EmptyState } from '../components/StateView';
import './ModelPerformancePage.css';

/**
 * 예측 성능 (#108). Prophet 기준선 vs LightGBM 글로벌 비교
 * GET /model-versions (#107/#109). 같은 이름 옛 버전도 오니 isActive만 씀
 * metrics 키는 전부 선택 (metrics 자체가 null일 수도) → 없는 값은 "-"
 * 스타일은 index.css가 다른 PR(#95)과 겹치지 않게 ModelPerformancePage.css에 따로 둠
 */

const BASELINE = 'menu_demand'; // 기준선 (Prophet)
const TARGET = 'menu_demand_lgbm_global'; // 비교 모델 (LightGBM 글로벌)

const MODEL_LABELS: Record<string, string> = { [BASELINE]: 'Prophet 기준선', [TARGET]: 'LightGBM 글로벌' };
const ALGORITHM_LABELS: Record<string, string> = { prophet: 'Prophet', lightgbm: 'LightGBM' };

const modelLabel = (model: ModelVersion) => MODEL_LABELS[model.name] ?? model.name;
const algorithmLabel = (value: string) => ALGORITHM_LABELS[value.toLowerCase()] ?? (value || '-');
const datasetLabel = (value: string) => {
  if (!value) return '-';
  if (value.toLowerCase() === 'maven') return 'Maven 카페';
  if (/vending|자판기/i.test(value)) return '자판기';
  return value;
};

const isNumber = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);
const fixed = (value: number | null | undefined, digits: number) => (isNumber(value) ? value.toFixed(digits) : '-');
const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
const dot = (value: string) => value.slice(0, 10).replace(/-/g, '.');
const periodText = (period?: { from?: string | null; to?: string | null } | null) =>
  period && (period.from || period.to) ? `${period.from ? dot(period.from) : '?'} ~ ${period.to ? dot(period.to) : '?'}` : '-';
const datasetOf = (model: ModelVersion) => model.metrics?.dataset ?? '';
const wapeOf = (model?: ModelVersion) => model?.metrics?.wape;

/** 백테스트 점: 값 이상한 건 빼고 날짜순, 최대 60개 */
const backtestOf = (model: ModelVersion): BacktestPoint[] =>
  (model.metrics?.backtestSample ?? [])
    .filter((point) => point && typeof point.ds === 'string' && isNumber(point.actual) && isNumber(point.pred))
    .sort((a, b) => a.ds.localeCompare(b.ds))
    .slice(-60);

/** 기준선 대비 개선율 카드. 개선율 = (기준선 - 모델) / 기준선 */
function ImprovementCard({ baseline, target }: { baseline?: ModelVersion; target?: ModelVersion }) {
  const before = wapeOf(baseline);
  const after = wapeOf(target);
  const ready = isNumber(before) && isNumber(after) && before > 0;
  const rate = ready ? (before - after) / before : 0;
  const rateText = `${Math.round(Math.abs(rate) * 100)}%`;

  return (
    <section className="perf-card perf-hero">
      <div className="perf-hero-text">
        <p className="perf-eyebrow"><Icon name="sparkle" size={15} /> 기준선 대비</p>
        {ready
          ? <h2>{rate >= 0 ? <>예측 오차 <b>{rateText} 개선</b></> : <>예측 오차 <b className="worse">{rateText} 증가</b></>}</h2>
          : <h2>개선율을 계산할 수 없어요</h2>}
        <p>{ready
          ? `${modelLabel(target!)} 모델이 ${modelLabel(baseline!)}보다 ${rate >= 0 ? '실제 판매량에 더 가깝게' : '덜 정확하게'} 예측해요.`
          : !baseline ? '기준선(Prophet) 모델 정보가 없어요.' : !target ? '비교할 LightGBM 모델 정보가 없어요.' : 'WAPE 값이 없는 모델이 있어요.'}</p>
      </div>
      <div className="perf-hero-compare" aria-label="WAPE 비교">
        <div><small>{baseline ? modelLabel(baseline) : 'Prophet 기준선'}</small><strong>{fixed(before, 3)}</strong><span>{isNumber(before) ? `평균 ${percent(before)} 빗나감` : '-'}</span></div>
        <Icon name="arrow" size={22} />
        <div className="target"><small>{target ? modelLabel(target) : 'LightGBM 글로벌'}</small><strong>{fixed(after, 3)}</strong><span>{isNumber(after) ? `평균 ${percent(after)} 빗나감` : '-'}</span></div>
      </div>
    </section>
  );
}

/** 모델 비교 표 */
function ModelTable({ models }: { models: ModelVersion[] }) {
  const best = Math.min(...models.map((model) => wapeOf(model)).filter(isNumber));
  return (
    <section className="perf-card">
      <div className="perf-card-heading">
        <div><h2>모델 비교</h2><p>지금 사용 중인 모델만 보여줘요.</p></div>
      </div>
      <div className="perf-guide">
        <p><b>WAPE</b> 예측이 실제 판매량에서 평균적으로 몇 % 빗나갔는지예요. <em>낮을수록 좋아요.</em></p>
        <p><b>MAE</b> 하루 평균 몇 개(잔)나 빗나갔는지예요. <em>낮을수록 좋아요.</em></p>
      </div>
      <table className="perf-table">
        <thead><tr><th>모델</th><th>알고리즘</th><th className="right">WAPE</th><th className="right">MAE</th><th>데이터셋</th><th>학습 기간</th><th>검증 기간</th></tr></thead>
        <tbody>{models.map((model) => {
          const wape = wapeOf(model);
          return (
            <tr key={model.id} className={model.name === TARGET ? 'perf-target-row' : ''}>
              <td>
                <div className="perf-model-name">
                  <strong>{modelLabel(model)}</strong>
                  {model.name === BASELINE && <span className="perf-role">기준선</span>}
                  {model.name === TARGET && <span className="perf-role target">비교 모델</span>}
                </div>
                <small className="perf-model-meta">{model.name} · v{model.version}</small>
              </td>
              <td>{algorithmLabel(model.algorithm)}</td>
              <td className="right">
                <strong className={`perf-wape ${isNumber(wape) && wape === best && models.length > 1 ? 'best' : ''}`}>{fixed(wape, 3)}</strong>
                {isNumber(wape) && <small className="perf-sub">{percent(wape)}</small>}
              </td>
              <td className="right">{fixed(model.metrics?.mae, 2)}</td>
              <td>{datasetLabel(datasetOf(model))}</td>
              <td>{periodText(model.metrics?.trainPeriod)}</td>
              <td>{periodText(model.metrics?.testPeriod)}</td>
            </tr>
          );
        })}</tbody>
      </table>
    </section>
  );
}

/** 백테스트 선 그래프 (실제 vs 예측). 마우스 올리면 그날 값 보여줌 */
function BacktestChart({ points }: { points: BacktestPoint[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const width = 900, height = 280, left = 52, right = 20, top = 20, bottom = 36;
  const values = points.flatMap((point) => [point.actual, point.pred]);
  const low = Math.min(...values), high = Math.max(...values);
  // 눈금: 범위를 4~5칸으로 나누는 깔끔한 간격 (1, 2, 5 × 10ⁿ)
  const rough = Math.max(high - low, 1) / 4;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((unit) => unit * magnitude).find((unit) => unit >= rough) ?? rough;
  const min = Math.max(0, Math.floor(low / step) * step);
  const max = Math.max(min + step, Math.ceil(high / step) * step);
  const ticks = Array.from({ length: Math.round((max - min) / step) + 1 }, (_, index) => min + index * step);
  const x = (index: number) => left + (points.length === 1 ? (width - left - right) / 2 : (index * (width - left - right)) / (points.length - 1));
  const y = (value: number) => top + ((max - value) / (max - min)) * (height - top - bottom);
  const line = (key: 'actual' | 'pred') => points.map((point, index) => `${x(index)},${y(point[key])}`).join(' ');
  const labelEvery = Math.max(1, Math.ceil(points.length / 8));
  const shortDate = (ds: string) => `${Number(ds.slice(5, 7))}/${Number(ds.slice(8, 10))}`;

  const move = (event: PointerEvent<SVGRectElement>) => {
    const box = event.currentTarget.ownerSVGElement!.getBoundingClientRect();
    const svgX = ((event.clientX - box.left) / box.width) * width;
    const index = points.length === 1 ? 0 : Math.round(((svgX - left) / (width - left - right)) * (points.length - 1));
    setHover(Math.min(points.length - 1, Math.max(0, index)));
  };

  const point = hover === null ? null : points[hover];
  const tipX = hover === null ? 0 : Math.min(Math.max(x(hover) - 70, left), width - right - 140);
  return (
    <svg className="perf-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`날짜별 실제 판매량과 예측 판매량 선 그래프 (${points.length}일)`}>
      {ticks.map((value) => <g key={value}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} stroke="#e9edf2" strokeDasharray="3 4" /><text x={left - 10} y={y(value) + 4} textAnchor="end">{value.toLocaleString()}</text></g>)}
      {points.map((entry, index) => (index % labelEvery === 0 || index === points.length - 1) && <text key={entry.ds} x={x(index)} y={height - 12} textAnchor="middle">{shortDate(entry.ds)}</text>)}
      <polyline points={line('actual')} fill="none" stroke="#5b6b82" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      <polyline points={line('pred')} fill="none" stroke="#2873da" strokeWidth="2.5" strokeDasharray="7 5" strokeLinejoin="round" strokeLinecap="round" />
      {point && hover !== null && <g className="perf-chart-hover">
        <line x1={x(hover)} x2={x(hover)} y1={top} y2={height - bottom} stroke="#b8c3d1" />
        <circle cx={x(hover)} cy={y(point.actual)} r="4.5" fill="white" stroke="#5b6b82" strokeWidth="2.5" />
        <circle cx={x(hover)} cy={y(point.pred)} r="4.5" fill="white" stroke="#2873da" strokeWidth="2.5" />
        <rect x={tipX} y={top + 2} width="140" height="62" rx="7" fill="#1d2b40" />
        <text className="tip-title" x={tipX + 12} y={top + 21}>{dot(point.ds)}</text>
        <text className="tip" x={tipX + 12} y={top + 39}>실제 {point.actual.toLocaleString()}</text>
        <text className="tip pred" x={tipX + 12} y={top + 56}>예측 {point.pred.toLocaleString()}</text>
      </g>}
      <rect x={left} y={top} width={width - left - right} height={height - top - bottom} fill="transparent" onPointerMove={move} onPointerLeave={() => setHover(null)} />
    </svg>
  );
}

/** 백테스트 카드: 모델 고르기 + 그래프 */
function BacktestCard({ models, defaultId }: { models: ModelVersion[]; defaultId?: number }) {
  const withSample = models.filter((model) => backtestOf(model).length > 0);
  const [chosenId, setChosenId] = useState<number | undefined>(defaultId);
  const chosen = withSample.find((model) => model.id === chosenId) ?? withSample[0];
  const points = chosen ? backtestOf(chosen) : [];

  return (
    <section className="perf-card">
      <div className="perf-card-heading">
        <div><h2>백테스트: 실제 vs 예측</h2><p>지난 기간을 모델이 얼마나 맞혔는지 날짜별로 보여줘요.</p></div>
        {withSample.length > 0 && <label className="perf-select"><span>모델</span>
          <select value={chosen?.id} onChange={(event) => setChosenId(Number(event.target.value))}>
            {withSample.map((model) => <option key={model.id} value={model.id}>{modelLabel(model)} ({algorithmLabel(model.algorithm)})</option>)}
          </select>
        </label>}
      </div>
      {chosen ? <>
        <div className="perf-legend">
          <span><i className="actual" />실제 판매량</span>
          <span><i className="pred" />예측</span>
          <small>{dot(points[0].ds)} ~ {dot(points[points.length - 1].ds)} · {points.length}일</small>
        </div>
        <div className="perf-chart-wrap"><BacktestChart key={chosen.id} points={points} /></div>
      </> : <EmptyState icon="chart" title="백테스트 데이터가 없어요" description="등록된 모델에 날짜별 실제·예측 값이 아직 없어요." />}
    </section>
  );
}

/** 예측 성능 화면 */
export function ModelPerformancePage() {
  const versions = useAsync(() => modelVersionsApi.list(), []);
  const [dataset, setDataset] = useState<string | null>(null);

  return (
    <div className="content perf-page">
      <PageHeading title="예측 성능" description="AI가 메뉴 판매량을 얼마나 정확하게 예측하는지 보여줘요." />
      <AsyncView state={versions}
        isEmpty={(list) => !list.some((model) => model.isActive)}
        empty={<section className="perf-card"><EmptyState icon="chart" title="아직 예측 모델 정보가 없어요" description="예측 모델이 학습·등록되면 평균 오차와 백테스트 결과가 여기에 나와요." /></section>}>
        {(list) => {
          const active = list.filter((model) => model.isActive);
          // Maven 먼저, 데이터셋 없는 모델은 맨 뒤 "기타"
          const datasets = [...new Set(active.map(datasetOf))].sort((a, b) => Number(b === 'maven') - Number(a === 'maven') || Number(a === '') - Number(b === ''));
          const current = dataset !== null && datasets.includes(dataset) ? dataset : datasets[0];
          // 기준선 → 비교 모델 → 나머지 순. 같은 이름이 여럿이면 최신(앞쪽)
          const rank = (model: ModelVersion) => (model.name === BASELINE ? 0 : model.name === TARGET ? 1 : 2);
          const models = active.filter((model) => datasetOf(model) === current).sort((a, b) => rank(a) - rank(b));
          const baseline = models.find((model) => model.name === BASELINE);
          const target = models.find((model) => model.name === TARGET);
          return <>
            {datasets.length > 1 && <div className="perf-dataset-tabs" role="tablist" aria-label="데이터셋">
              {datasets.map((value) => <button key={value || 'none'} type="button" role="tab" aria-selected={value === current} className={value === current ? 'active' : ''} onClick={() => setDataset(value)}>{value ? datasetLabel(value) : '기타'}</button>)}
            </div>}
            <ImprovementCard baseline={baseline} target={target} />
            <ModelTable models={models} />
            <BacktestCard key={current} models={models} defaultId={target?.id} />
          </>;
        }}
      </AsyncView>
    </div>
  );
}
