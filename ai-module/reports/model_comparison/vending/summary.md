# 모델 비교 결과 (vending, 예측 단위: category)

- 롤링 백테스트: 7일 예측 x 4번, 매 fold 마다 그 시점까지 데이터로 재학습
- 주 지표 WAPE = sum|실제-예측| / sum(실제), 낮을수록 좋음

## 전체
| model | wape | mae | rmse |
|---|---|---|---|
| lgbm_calendar | 0.274 | 1.993 | 2.618 |
| naive_lag7 | 0.29 | 2.107 | 2.752 |
| lgbm_calendar+lag | 0.303 | 2.204 | 2.851 |
| prophet_per_series | 0.388 | 2.819 | 3.883 |

## 매장별 WAPE
| model | 1 |
|---|---|
| lgbm_calendar | 0.274 |
| lgbm_calendar+lag | 0.303 |
| naive_lag7 | 0.29 |
| prophet_per_series | 0.388 |

## 분류별 WAPE
| model | Coffee | Drinking Chocolate |
|---|---|---|
| lgbm_calendar | 0.216 | 0.561 |
| lgbm_calendar+lag | 0.246 | 0.585 |
| naive_lag7 | 0.21 | 0.681 |
| prophet_per_series | 0.342 | 0.612 |

그래프: wape_by_model.png
