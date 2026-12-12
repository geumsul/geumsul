import { useState, type PointerEvent } from 'react';
import { modelVersionsApi } from '../api';
import type { BacktestPoint, ModelVersion } from '../types';
import { useAsync } from '../hooks/useAsync';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { AsyncView, EmptyState } from '../components/StateView';
import './ModelPerformancePage.css';

/**
 * 예측 성능 (#108). 기준선(지난주 같은 요일) · Prophet(이전 모델) · LightGBM 글로벌 비교 (#182)
 * GET /model-versions (#107/#109). 같은 이름 옛 버전도 오니 isActive만 씀
 * metrics 키는 전부 선택 (metrics 자체가 null일 수도) → 없는 값은 "-"
 * 기준선은 지표만 등록됨 (#180/#181). 기준선이 없으면 예전처럼 Prophet과 비교 (선 2개·표 2행)
 * 스타일은 index.css가 다른 PR(#95)과 겹치지 않게 ModelPerformancePage.css에 따로 둠
 */

const BASELINE = 'menu_demand_naive_lag7'; // 기준선 (지난주 같은 요일)
const PREVIOUS = 'menu_demand'; // 이전 모델 (Prophet)
const TARGET = 'menu_demand_lgbm_global'; // 서비스 모델 (LightGBM 글로벌). 서버 설정 DRAFT_MODEL_NAME 기본값과 같음 (초안 생성에 쓰는 모델)

const MODEL_LABELS: Record<string, string> = { [BASELINE]: '기준선 (지난주 같은 요일)', [PREVIOUS]: 'Prophet (이전 모델)', [TARGET]: 'LightGBM 글로벌' };
const ALGORITHM_LABELS: Record<string, string> = { naive: '단순 규칙', prophet: 'Prophet', lightgbm: 'LightGBM' };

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
/** 정확도 = 1 − WAPE. WAPE가 0~1 밖이면 마이너스 등 어색한 값이 돼서 null → "-" */
const accuracyOf = (wape: number | null | undefined) => (isNumber(wape) && wape >= 0 && wape <= 1 ? 1 - wape : null);

/** 백테스트 점: 값 이상한 건 빼고 날짜순, 최대 60개 */
const backtestOf = (model: ModelVersion): BacktestPoint[] =>
  (model.metrics?.backtestSample ?? [])
    .filter((point) => point && typeof point.ds === 'string' && isNumber(point.actual) && isNumber(point.pred))
    .sort((a, b) => a.ds.localeCompare(b.ds))
    .slice(-60);

/** 기준선 대비 개선율 카드. 개선율 = (기준선 - 모델) / 기준선. 기준선이 없으면 Prophet(이전 모델)과 비교 */
function ImprovementCard({ baseline, target }: { baseline?: ModelVersion; target?: ModelVersion }) {
  const before = wapeOf(baseline);
  const after = wapeOf(target);
  const ready = isNumber(before) && isNumber(after) && before > 0;
  const rate = ready ? (before - after) / before : 0;
  const rateText = `${(Math.abs(rate) * 100).toFixed(1)}%`; // 발표 표(#165)와 같게 소수 1자리 (43.6%)

  return (
    <section className="perf-card perf-hero">
      <div className="perf-hero-text">
        <p className="perf-eyebrow"><Icon name="sparkle" size={15} /> {baseline?.name === PREVIOUS ? '이전 모델 대비' : '기준선 대비'}</p>
        {ready
          ? <h2>{rate >= 0 ? <>예측 오차 <b>{rateText} 개선</b></> : <>예측 오차 <b className="worse">{rateText} 증가</b></>}</h2>
          : <h2>개선율을 계산할 수 없어요</h2>}
        <p>{ready
          ? `${modelLabel(target!)} 모델이 ${modelLabel(baseline!)}보다 ${rate >= 0 ? '실제 판매량에 더 가깝게' : '덜 정확하게'} 예측해요.`
          : !baseline ? '기준선(지난주 같은 요일) 모델 정보가 없어요.' : !target ? '비교할 LightGBM 모델 정보가 없어요.' : 'WAPE 값이 없는 모델이 있어요.'}</p>
      </div>
      <div className="perf-hero-compare" aria-label="WAPE 비교">
        <div><small>{baseline ? modelLabel(baseline) : '기준선'}</small><strong>{fixed(before, 3)}</strong><span>{isNumber(before) ? `평균 ${percent(before)} 빗나감` : '-'}</span></div>
        <Icon name="arrow" size={22} />
        <div className="target"><small>{target ? modelLabel(target) : 'LightGBM 글로벌'}</small><strong>{fixed(after, 3)}</strong><span>{isNumber(after) ? `평균 ${percent(after)} 빗나감` : '-'}</span></div>
      </div>
    </section>
  );
}

/** 모델 비교 표. 정확도(1 − WAPE)는 전체 합산 값만 (분류별은 WAPE가 1을 넘는 분류가 있어 안 넣음) */
function ModelTable({ models, dataset }: { models: ModelVersion[]; dataset: string }) {
  const best = Math.min(...models.map((model) => wapeOf(model)).filter(isNumber));
  return (
    <section className="perf-card">
      <div className="perf-card-heading">
        <div><h2>모델 비교</h2><p>서비스 모델과 비교용 모델의 검증 결과예요.</p></div>
      </div>
      <div className="perf-guide">
        <p><b>정확도</b> 1 − WAPE예요. <em>높을수록 좋아요.</em></p>
        <p><b>WAPE</b> 예측이 실제 판매량에서 평균적으로 몇 % 빗나갔는지예요. <em>낮을수록 좋아요.</em></p>
        <p><b>MAE</b> 하루 평균 몇 개(잔)나 빗나갔는지예요. <em>낮을수록 좋아요.</em></p>
      </div>
      <table className="perf-table">
        <thead><tr><th>모델</th><th>알고리즘</th><th>정확도</th><th className="right">WAPE</th><th className="right">MAE</th><th>데이터셋</th><th>학습 기간</th><th>검증 기간</th></tr></thead>
        <tbody>{models.map((model) => {
          const wape = wapeOf(model);
          const accuracy = accuracyOf(wape);
          const isBest = isNumber(wape) && wape === best && models.length > 1;
          return (
            <tr key={model.id} className={model.name === TARGET ? 'perf-target-row' : ''}>
              <td>
                <div className="perf-model-name">
                  <strong>{modelLabel(model)}</strong>
                  {model.name === BASELINE && <span className="perf-role">기준선</span>}
                  {model.name === PREVIOUS && <span className="perf-role">이전 모델</span>}
                  {model.name === TARGET && <span className="perf-role target">서비스 모델</span>}
                </div>
                <small className="perf-model-meta">{model.name} · v{model.version}</small>
              </td>
              <td>{algorithmLabel(model.algorithm)}</td>
              <td className="perf-accuracy">
                <strong className={`perf-wape ${isBest ? 'best' : ''}`}>{accuracy === null ? '-' : `${Math.round(accuracy * 100)}%`}</strong>
                {accuracy !== null && <small className="perf-sub">실제 판매 100개당 예측이 평균 {Math.round(wape! * 100)}개쯤 빗나갔어요</small>}
              </td>
              <td className="right">
                <strong className={`perf-wape ${isBest ? 'best' : ''}`}>{fixed(wape, 3)}</strong>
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
      {/* 숫자가 사장님 매장에서 잰 값이 아니라는 단서. 문구가 Maven 기준이라 Maven 탭에서만 */}
      {dataset.toLowerCase() === 'maven' && <p className="perf-note">※ 공개 카페 데이터(Maven) 매장 3곳 · 4주 검증, 전체 합산 기준</p>}
    </section>
  );
}

/**
 * 백테스트 선 그래프 (실제 vs 예측). 마우스 올리면 그날 값 보여줌
 * baseline: 날짜(ds) → 기준선 예측. 있으면 회색 점선으로 세 번째 선 (날짜가 없는 날은 건너뜀)
 */
function BacktestChart({ points, baseline }: { points: BacktestPoint[]; baseline?: Map<string, number> }) {
  const [hover, setHover] = useState<number | null>(null);
  const width = 900, height = 280, left = 52, right = 20, top = 20, bottom = 36;
  const baseValue = (ds: string) => baseline?.get(ds);
  const values = points.flatMap((point) => [point.actual, point.pred, baseValue(point.ds)]).filter(isNumber);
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
  const baseLine = points.flatMap((point, index) => { const value = baseValue(point.ds); return isNumber(value) ? [`${x(index)},${y(value)}`] : []; }).join(' ');
  const labelEvery = Math.max(1, Math.ceil(points.length / 8));
  const shortDate = (ds: string) => `${Number(ds.slice(5, 7))}/${Number(ds.slice(8, 10))}`;

  const move = (event: PointerEvent<SVGRectElement>) => {
    const box = event.currentTarget.ownerSVGElement!.getBoundingClientRect();
    const svgX = ((event.clientX - box.left) / box.width) * width;
    const index = points.length === 1 ? 0 : Math.round(((svgX - left) / (width - left - right)) * (points.length - 1));
    setHover(Math.min(points.length - 1, Math.max(0, index)));
  };

  const point = hover === null ? null : points[hover];
  const pointBase = point ? baseValue(point.ds) : undefined;
  // 그날 오차 = 예측 − 실제 (+면 많이 예측). %는 실제 대비, 실제가 0이면 % 생략
  const error = point ? point.pred - point.actual : 0;
  const errorText = point
    ? `오차 ${error > 0 ? '+' : ''}${error.toLocaleString(undefined, { maximumFractionDigits: 1 })}개${point.actual !== 0 ? ` (${error > 0 ? '+' : ''}${((error / point.actual) * 100).toFixed(1)}%)` : ''}`
    : '';
  const tipWidth = 180;
  const tipX = hover === null ? 0 : Math.min(Math.max(x(hover) - tipWidth / 2, left), width - right - tipWidth);
  return (
    <svg className="perf-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`날짜별 실제 판매량과 예측 판매량${baseLine ? '·기준선' : ''} 선 그래프 (${points.length}일)`}>
      {ticks.map((value) => <g key={value}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} stroke="#e9edf2" strokeDasharray="3 4" /><text x={left - 10} y={y(value) + 4} textAnchor="end">{value.toLocaleString()}</text></g>)}
      {points.map((entry, index) => (index % labelEvery === 0 || index === points.length - 1) && <text key={entry.ds} x={x(index)} y={height - 12} textAnchor="middle">{shortDate(entry.ds)}</text>)}
      {baseLine && <polyline points={baseLine} fill="none" stroke="#a7b1be" strokeWidth="2" strokeDasharray="3 4" strokeLinejoin="round" strokeLinecap="round" />}
      <polyline points={line('actual')} fill="none" stroke="#5b6b82" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      <polyline points={line('pred')} fill="none" stroke="#2873da" strokeWidth="2.5" strokeDasharray="7 5" strokeLinejoin="round" strokeLinecap="round" />
      {point && hover !== null && <g className="perf-chart-hover">
        <line x1={x(hover)} x2={x(hover)} y1={top} y2={height - bottom} stroke="#b8c3d1" />
        <circle cx={x(hover)} cy={y(point.actual)} r="4.5" fill="white" stroke="#5b6b82" strokeWidth="2.5" />
        <circle cx={x(hover)} cy={y(point.pred)} r="4.5" fill="white" stroke="#2873da" strokeWidth="2.5" />
        {isNumber(pointBase) && <circle cx={x(hover)} cy={y(pointBase)} r="4" fill="white" stroke="#a7b1be" strokeWidth="2" />}
        <rect x={tipX} y={top + 2} width={tipWidth} height={isNumber(pointBase) ? 96 : 79} rx="7" fill="#1d2b40" />
        <text className="tip-title" x={tipX + 12} y={top + 21}>{dot(point.ds)}</text>
        <text className="tip" x={tipX + 12} y={top + 39}>실제 {point.actual.toLocaleString()}</text>
        <text className="tip pred" x={tipX + 12} y={top + 56}>예측 {point.pred.toLocaleString()}</text>
        <text className="tip" x={tipX + 12} y={top + 73}>{errorText}</text>
        {isNumber(pointBase) && <text className="tip base" x={tipX + 12} y={top + 90}>기준선 {pointBase.toLocaleString()}</text>}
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
  // 기준선 예측을 날짜로 맞춰 세 번째 선으로. 기준선 자체를 고르면 안 그림
  const baselineModel = withSample.find((model) => model.name === BASELINE);
  const baseline = baselineModel && chosen && baselineModel.id !== chosen.id
    ? new Map(backtestOf(baselineModel).map((point) => [point.ds, point.pred]))
    : undefined;
  const hasBaseline = !!baseline && points.some((point) => baseline.has(point.ds));
  // 범례 옆 요약: 비교표와 같은 metrics 값 그대로 (새로 계산하지 않음). 기준선 정확도는 값이 있을 때만
  const chosenAccuracy = chosen ? accuracyOf(wapeOf(chosen)) : null;
  const baselineInfo = models.find((model) => model.name === BASELINE);
  const baselineAccuracy = baselineInfo && baselineInfo.id !== chosen?.id ? accuracyOf(wapeOf(baselineInfo)) : null;
  const summary = chosen ? [
    chosenAccuracy !== null && `정확도 ${Math.round(chosenAccuracy * 100)}%`,
    isNumber(wapeOf(chosen)) && `WAPE ${fixed(wapeOf(chosen), 3)}`,
    isNumber(chosen.metrics?.mae) && `MAE ${fixed(chosen.metrics?.mae, 2)}`,
    baselineAccuracy !== null && `기준선 정확도 ${Math.round(baselineAccuracy * 100)}%`,
  ].filter(Boolean).join(' · ') : '';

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
          {hasBaseline && <span><i className="base" />{MODEL_LABELS[BASELINE]}</span>}
          {summary && <span className="perf-legend-summary">{summary}</span>}
          <small>{dot(points[0].ds)} ~ {dot(points[points.length - 1].ds)} · {points.length}일</small>
        </div>
        <div className="perf-chart-wrap"><BacktestChart key={chosen.id} points={points} baseline={hasBaseline ? baseline : undefined} /></div>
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
          // 기준선 → 이전 모델(Prophet) → 비교 모델 → 나머지 순. 같은 이름이 여럿이면 최신(앞쪽)
          const order = [BASELINE, PREVIOUS, TARGET];
          const rank = (model: ModelVersion) => (order.includes(model.name) ? order.indexOf(model.name) : order.length);
          const models = active.filter((model) => datasetOf(model) === current).sort((a, b) => rank(a) - rank(b));
          // 개선율 카드: 기준선이 아직 없으면 (AI 적재 전) 예전처럼 Prophet과 비교
          const baseline = models.find((model) => model.name === BASELINE) ?? models.find((model) => model.name === PREVIOUS);
          const target = models.find((model) => model.name === TARGET);
          return <>
            {datasets.length > 1 && <div className="perf-dataset-tabs" role="tablist" aria-label="데이터셋">
              {datasets.map((value) => <button key={value || 'none'} type="button" role="tab" aria-selected={value === current} className={value === current ? 'active' : ''} onClick={() => setDataset(value)}>{value ? datasetLabel(value) : '기타'}</button>)}
            </div>}
            <ImprovementCard baseline={baseline} target={target} />
            <ModelTable models={models} dataset={current} />
            <BacktestCard key={current} models={models} defaultId={target?.id} />
          </>;
        }}
      </AsyncView>
    </div>
  );
}
