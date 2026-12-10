# 모델 비교 결과 (french_bakery, 예측 단위: category)

- 롤링 백테스트: 7일 예측 x 4번, 매 fold 마다 그 시점까지 데이터로 재학습
- 주 지표 WAPE = sum|실제-예측| / sum(실제), 낮을수록 좋음

## 전체
| model | wape | mae | rmse |
|---|---|---|---|
| lgbm_calendar | 0.298 | 3.73 | 9.688 |
| lgbm_calendar+month_edge | 0.302 | 3.77 | 9.701 |
| lgbm_calendar+lag | 0.348 | 4.352 | 11.704 |
| naive_lag7 | 0.389 | 4.857 | 12.477 |
| prophet_per_series | 1.066 | 13.327 | 37.273 |

## 매장별 WAPE
| model | 1 |
|---|---|
| lgbm_calendar | 0.298 |
| lgbm_calendar+lag | 0.348 |
| lgbm_calendar+month_edge | 0.302 |
| naive_lag7 | 0.389 |
| prophet_per_series | 1.066 |

## 분류별 WAPE
| model | BAGUETTE | BANETTE | BANETTINE | BOISSON 33CL | BOULE 200G | BOULE 400G | BRIOCHE | CAFE OU EAU | CAMPAGNE | CEREAL BAGUETTE | CHAUSSON AUX POMMES | COMPLET | COOKIE | CROISSANT | CROISSANT AMANDES | FICELLE | FORMULE SANDWICH | KOUIGN AMANN | MOISSON | PAIN | PAIN AU CHOCOLAT | PAIN AUX RAISINS | PAIN BANETTE | PAIN CHOCO AMANDES | QUIM BREAD | SAND JB EMMENTAL | SANDWICH COMPLET | SEIGLE | SPECIAL BREAD | TARTELETTE | TRADITIONAL BAGUETTE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lgbm_calendar | 0.207 | 0.273 | 0.231 | 0.8 | 0.38 | 0.375 | 0.6 | 1.042 | 0.269 | 0.501 | 0.64 | 0.28 | 0.699 | 0.202 | 0.484 | 0.391 | 0.473 | 0.671 | 0.303 | 0.915 | 0.283 | 0.331 | 0.23 | 0.561 | 0.69 | 0.539 | 0.609 | 0.687 | 0.261 | 0.559 | 0.223 |
| lgbm_calendar+lag | 0.275 | 0.282 | 0.273 | 0.741 | 0.41 | 0.409 | 0.553 | 0.964 | 0.299 | 0.366 | 0.672 | 0.269 | 0.694 | 0.284 | 0.495 | 0.422 | 0.489 | 0.619 | 0.319 | 0.772 | 0.308 | 0.309 | 0.272 | 0.622 | 0.692 | 0.529 | 0.668 | 0.594 | 0.288 | 0.622 | 0.309 |
| lgbm_calendar+month_edge | 0.214 | 0.27 | 0.228 | 0.8 | 0.385 | 0.372 | 0.567 | 0.999 | 0.26 | 0.481 | 0.639 | 0.277 | 0.707 | 0.21 | 0.497 | 0.391 | 0.476 | 0.671 | 0.304 | 0.885 | 0.276 | 0.318 | 0.235 | 0.564 | 0.692 | 0.549 | 0.615 | 0.609 | 0.255 | 0.554 | 0.233 |
| naive_lag7 | 0.359 | 0.315 | 0.333 | 0.88 | 0.385 | 0.554 | 0.691 | 1.179 | 0.358 | 0.434 | 0.817 | 0.397 | 0.927 | 0.338 | 0.678 | 0.661 | 0.617 | 0.901 | 0.412 | 0.938 | 0.455 | 0.346 | 0.375 | 0.964 | 0.933 | 0.71 | 0.84 | 0.619 | 0.329 | 0.731 | 0.255 |
| prophet_per_series | 0.847 | 1.011 | 0.412 | 0.982 | 0.563 | 0.976 | 1.53 | 1.172 | 0.782 | 1.019 | 0.725 | 0.723 | 1.495 | 1.297 | 0.531 | 0.826 | 0.604 | 1.267 | 0.496 | 1.133 | 1.195 | 0.766 | 0.564 | 0.696 | 0.77 | 0.547 | 0.675 | 1.184 | 0.545 | 0.778 | 1.235 |

그래프: wape_by_model.png
