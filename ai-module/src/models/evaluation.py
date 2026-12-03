"""예측 평가 공통 코드 (#89).

평가 방식: 롤링 백테스트 (7일 예측을 여러 번 반복)
    서비스가 "다음 7일"을 예측하므로, 마지막 n_folds 주를 한 주씩 검증한다.
    fold 1: ~D-28 까지로 학습 → D-27~D-21 예측
    fold 2: ~D-21 까지로 학습 → D-20~D-14 예측 ...
    매 fold 마다 그 시점까지의 데이터로 다시 학습 = "데이터가 들어올 때마다 재학습" 과 같은 상황.
    미래 데이터가 학습에 섞이지 않도록 항상 날짜 순서로만 자른다.

지표
    WAPE (주 지표) = sum|실제-예측| / sum(실제)  → 판매 0인 날이 있어도 계산 가능 (MAPE 는 0으로 나누는 문제)
    MAE  = mean|실제-예측|                       → "하루 평균 몇 개 틀리나"
    RMSE = sqrt(mean((실제-예측)^2))             → 크게 틀린 날에 더 큰 벌점 (참고용)
"""
import numpy as np
import pandas as pd


def wape(actual, pred) -> float:
    actual = np.asarray(actual, dtype=float)
    pred = np.asarray(pred, dtype=float)
    total = actual.sum()
    return float(np.abs(actual - pred).sum() / total) if total > 0 else float("nan")


def mae(actual, pred) -> float:
    return float(np.mean(np.abs(np.asarray(actual, dtype=float) - np.asarray(pred, dtype=float))))


def rmse(actual, pred) -> float:
    return float(np.sqrt(np.mean((np.asarray(actual, dtype=float) - np.asarray(pred, dtype=float)) ** 2)))


def score(actual, pred) -> dict:
    return {"wape": wape(actual, pred), "mae": mae(actual, pred), "rmse": rmse(actual, pred)}


def backtest_cutoffs(dates: pd.Series, n_folds: int = 4, horizon: int = 7) -> list[pd.Timestamp]:
    """마지막 날짜에서 거꾸로 horizon 일씩 끊은 학습 마감일 목록 (오래된 것부터)."""
    last = pd.to_datetime(dates).max()
    return [last - pd.Timedelta(days=horizon * k) for k in range(n_folds, 0, -1)]


def split_by_cutoff(daily: pd.DataFrame, cutoff: pd.Timestamp, horizon: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    """cutoff 까지 = 학습, cutoff 다음날부터 horizon 일 = 검증."""
    dates = pd.to_datetime(daily["sale_date"])
    train = daily[dates <= cutoff]
    test = daily[(dates > cutoff) & (dates <= cutoff + pd.Timedelta(days=horizon))]
    return train, test
