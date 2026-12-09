# 모델 비교 결과 (maven, 예측 단위: category)

- 롤링 백테스트: 7일 예측 x 4번, 매 fold 마다 그 시점까지 데이터로 재학습
- 주 지표 WAPE = sum|실제-예측| / sum(실제), 낮을수록 좋음

## 전체
| model | wape | mae | rmse |
|---|---|---|---|
| lgbm_calendar+month_edge | 0.147 | 9.287 | 16.664 |
| lgbm_calendar+holiday | 0.148 | 9.326 | 16.501 |
| lgbm_calendar | 0.149 | 9.367 | 16.725 |
| lgbm_calendar+weather | 0.15 | 9.419 | 16.849 |
| lgbm_calendar+lag | 0.164 | 10.313 | 17.994 |
| naive_lag7 | 0.264 | 16.607 | 28.318 |

## 매장별 WAPE
| model | 3 | 5 | 8 |
|---|---|---|---|
| lgbm_calendar | 0.173 | 0.137 | 0.137 |
| lgbm_calendar+holiday | 0.17 | 0.135 | 0.139 |
| lgbm_calendar+lag | 0.188 | 0.15 | 0.154 |
| lgbm_calendar+month_edge | 0.17 | 0.137 | 0.136 |
| lgbm_calendar+weather | 0.171 | 0.139 | 0.139 |
| naive_lag7 | 0.286 | 0.25 | 0.256 |

## 분류별 WAPE
| model | Bakery | Branded | Coffee | Coffee beans | Drinking Chocolate | Flavours | Loose Tea | Packaged Chocolate | Tea |
|---|---|---|---|---|---|---|---|---|---|
| lgbm_calendar | 0.175 | 0.784 | 0.12 | 0.489 | 0.167 | 0.322 | 0.457 | 0.729 | 0.116 |
| lgbm_calendar+holiday | 0.174 | 0.791 | 0.116 | 0.506 | 0.164 | 0.346 | 0.479 | 0.752 | 0.115 |
| lgbm_calendar+lag | 0.182 | 0.756 | 0.123 | 0.517 | 0.182 | 0.469 | 0.462 | 0.647 | 0.129 |
| lgbm_calendar+month_edge | 0.175 | 0.796 | 0.119 | 0.491 | 0.162 | 0.308 | 0.46 | 0.74 | 0.116 |
| lgbm_calendar+weather | 0.179 | 0.795 | 0.12 | 0.49 | 0.163 | 0.318 | 0.467 | 0.743 | 0.119 |
| naive_lag7 | 0.238 | 1.349 | 0.195 | 1.081 | 0.262 | 0.88 | 1.003 | 1.126 | 0.203 |

그래프: wape_by_model.png
