# 모델 비교 결과 (maven, 예측 단위: category)

- 롤링 백테스트: 7일 예측 x 4번, 매 fold 마다 그 시점까지 데이터로 재학습
- 주 지표 WAPE = sum|실제-예측| / sum(실제), 낮을수록 좋음

## 전체
| model | wape | mae | rmse |
|---|---|---|---|
| lgbm_calendar | 0.149 | 9.367 | 16.725 |
| lgbm_calendar+lag | 0.164 | 10.313 | 17.994 |
| prophet_per_series | 0.205 | 12.934 | 21.801 |
| naive_lag7 | 0.264 | 16.607 | 28.318 |

## 매장별 WAPE
| model | 3 | 5 | 8 |
|---|---|---|---|
| lgbm_calendar | 0.173 | 0.137 | 0.137 |
| lgbm_calendar+lag | 0.188 | 0.15 | 0.154 |
| naive_lag7 | 0.286 | 0.25 | 0.256 |
| prophet_per_series | 0.221 | 0.192 | 0.203 |

## 분류별 WAPE
| model | Bakery | Branded | Coffee | Coffee beans | Drinking Chocolate | Flavours | Loose Tea | Packaged Chocolate | Tea |
|---|---|---|---|---|---|---|---|---|---|
| lgbm_calendar | 0.175 | 0.784 | 0.12 | 0.489 | 0.167 | 0.322 | 0.457 | 0.729 | 0.116 |
| lgbm_calendar+lag | 0.182 | 0.756 | 0.123 | 0.517 | 0.182 | 0.469 | 0.462 | 0.647 | 0.129 |
| naive_lag7 | 0.238 | 1.349 | 0.195 | 1.081 | 0.262 | 0.88 | 1.003 | 1.126 | 0.203 |
| prophet_per_series | 0.191 | 1.025 | 0.155 | 0.774 | 0.191 | 0.704 | 0.774 | 0.873 | 0.155 |

그래프: wape_by_model.png
