import type { BacktestPoint, ModelVersion } from '../types';

/**
 * mock 예측 성능 (#108). 서버 GET /model-versions 형식 (#109) 그대로, 최신순
 * - 기준선(지난주 같은 요일, #182): 지표만 등록 (#180). 학습 단계가 없어 학습 기간 없음
 * - Prophet(이전 모델)은 기간 값이 없음 → 화면에서 "-" 확인용
 * - id 0 은 옛 LightGBM 버전 (is_active false) → 화면 카드에 안 나와야 함
 */

/** 2023-06-03 ~ 06-30 백테스트 (28일). 주말에 조금 더 팔리는 모양 */
function backtest(errors: number[]): BacktestPoint[] {
  return Array.from({ length: 28 }, (_, index) => {
    const date = new Date(Date.UTC(2023, 5, 3 + index));
    const weekend = [0, 6].includes(date.getUTCDay());
    const actual = Math.round(390 + (weekend ? 55 : 0) + 18 * Math.sin(index / 2.3) + (index % 5) * 4);
    const pred = Math.round((actual * (1 + errors[index % errors.length])) * 10) / 10;
    return { ds: date.toISOString().slice(0, 10), actual, pred };
  });
}

const versions: ModelVersion[] = [
  {
    id: 3,
    name: 'menu_demand_naive_lag7',
    version: '2026.12.12',
    algorithm: 'naive',
    metrics: {
      dataset: 'maven',
      wape: 0.264,
      mae: 16.6,
      rmse: 27.9,
      testPeriod: { from: '2023-06-03', to: '2023-06-30' },
      backtestSample: backtest([0.14, -0.1, 0.18, -0.16, 0.08, 0.2, -0.13]),
    },
    isActive: true,
    trainedAt: '2026-12-12T01:00:00Z',
    createdAt: '2026-12-12T01:05:00Z',
  },
  {
    id: 2,
    name: 'menu_demand_lgbm_global',
    version: '2026.12.04',
    algorithm: 'lightgbm',
    metrics: {
      dataset: 'maven',
      wape: 0.149,
      mae: 9.367,
      rmse: 16.725,
      trainPeriod: { from: '2023-01-01', to: '2023-06-02' },
      testPeriod: { from: '2023-06-03', to: '2023-06-30' },
      backtestSample: backtest([-0.03, 0.04, 0.02, -0.05, 0.06, -0.02, 0.03]),
      folds: [{ fold: 1, trainWape: 0.12, testWape: 0.15, trainMae: 7.1, testMae: 9.0 }],
    },
    isActive: true,
    trainedAt: '2026-12-04T04:00:00Z',
    createdAt: '2026-12-04T04:10:00Z',
  },
  {
    id: 1,
    name: 'menu_demand',
    version: '2026.12.01',
    algorithm: 'prophet',
    metrics: {
      dataset: 'maven',
      wape: 0.205,
      mae: 12.934,
      rmse: 21.801,
      backtestSample: backtest([-0.08, 0.1, 0.05, -0.12, 0.09, -0.06, 0.11]),
    },
    isActive: true,
    trainedAt: null,
    createdAt: '2026-12-01T09:00:00Z',
  },
  {
    id: 0,
    name: 'menu_demand_lgbm_global',
    version: '2026.11.28',
    algorithm: 'lightgbm',
    metrics: { dataset: 'maven', wape: 0.171, mae: 10.8 },
    isActive: false,
    trainedAt: '2026-11-28T03:00:00Z',
    createdAt: '2026-11-28T03:05:00Z',
  },
];

export const modelVersionsMock = {
  list: (name?: string) => (name ? versions.filter((entry) => entry.name === name) : versions),
};
