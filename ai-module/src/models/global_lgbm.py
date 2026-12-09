"""글로벌 LightGBM 수요 예측 (#89).

여러 매장 x 분류(또는 메뉴)의 일 판매량을 "모델 하나"로 학습한다.
매장별로 따로 학습하면 데이터가 적어 과적합되기 쉬워서 (멘토 피드백), 매장 id 와 분류를 피처로 넣고
모든 매장 데이터에서 공통 패턴(요일, 추세, 분류별 수준)을 함께 배우게 한다.

피처는 FEATURE_SETS 로 묶어서 관리한다.
    - 피처 조합별 성능 비교 (발표용)
    - 나중에 신규 매장 실험(leave-one-store-out)은 최근 판매량이 없으므로 "calendar" 세트만 쓰면 된다.

최근 판매량 피처는 모두 7일 이상 과거 값만 쓴다 (lag_7, lag_14, 7일 전 기준 이동평균).
→ 다음 7일을 한 번에 예측할 때 아직 모르는 날의 판매량이 피처에 들어가지 않는다.
"""
import lightgbm as lgb
import numpy as np
import pandas as pd

CALENDAR_FEATURES = ["store_id", "item", "dow", "is_weekend", "day", "month", "t"]
LAG_FEATURES = ["lag_7", "lag_14", "rmean_7", "rmean_28"]

# #139 피처 추가 실험: calendar 에 하나씩만 더해서 비교한다
MONTH_EDGE_FEATURES = ["is_month_start", "is_month_end"]  # 월초 3일·월말 3일 (월급날 전후 수요 변화 가정)
HOLIDAY_FEATURES = ["is_holiday"]                         # src/features/external.py (지역을 아는 데이터셋만)
WEATHER_FEATURES = ["temp_max", "precip"]                 # src/features/external.py (실험만, 서비스 반영 안 함)

FEATURE_SETS = {
    "calendar": CALENDAR_FEATURES,
    "calendar+lag": CALENDAR_FEATURES + LAG_FEATURES,
    "calendar+month_edge": CALENDAR_FEATURES + MONTH_EDGE_FEATURES,
    "calendar+holiday": CALENDAR_FEATURES + HOLIDAY_FEATURES,
    "calendar+weather": CALENDAR_FEATURES + WEATHER_FEATURES,
}
CATEGORICAL = ["store_id", "item"]

LGBM_PARAMS = {
    "objective": "poisson",  # 판매량은 0 이상의 개수 → 음수 예측이 안 나오는 포아송 손실
    "n_estimators": 300,
    "learning_rate": 0.05,
    "num_leaves": 15,
    "min_child_samples": 10,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "verbose": -1,
}


def make_features(daily: pd.DataFrame, level: str) -> pd.DataFrame:
    """일별 데이터(store_id, level, sale_date, quantity) → 학습용 피처. item 은 level 컬럼(분류 또는 메뉴)."""
    df = daily.rename(columns={level: "item"}).copy()
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df = df.sort_values(["store_id", "item", "sale_date"]).reset_index(drop=True)

    # 달력 피처
    df["dow"] = df["sale_date"].dt.day_of_week
    df["is_weekend"] = (df["dow"] >= 5).astype(int)
    df["day"] = df["sale_date"].dt.day
    df["month"] = df["sale_date"].dt.month
    df["t"] = (df["sale_date"] - df["sale_date"].min()).dt.days  # 전체 추세용 날짜 순번
    df["is_month_start"] = (df["day"] <= 3).astype(int)                                # #139 월초 3일
    df["is_month_end"] = (df["day"] > df["sale_date"].dt.days_in_month - 3).astype(int)  # #139 월말 3일

    # 최근 판매량 피처 (7일 이상 과거만)
    grouped = df.groupby(["store_id", "item"])["quantity"]
    df["lag_7"] = grouped.shift(7)
    df["lag_14"] = grouped.shift(14)
    df["rmean_7"] = grouped.transform(lambda s: s.shift(7).rolling(7, min_periods=1).mean())
    df["rmean_28"] = grouped.transform(lambda s: s.shift(7).rolling(28, min_periods=1).mean())

    for col in CATEGORICAL:
        df[col] = df[col].astype("category")
    return df


def fit_predict(
    features: pd.DataFrame, train_mask, test_mask, feature_set: str = "calendar+lag", return_train: bool = False
):
    """train_mask 행으로 학습해서 test_mask 행을 예측. 예측값은 0 이상.

    return_train=True 면 (검증 예측, 학습 실제값, 학습 예측) 을 돌려준다 → fold 별 학습 오차(과적합 확인)용.
    """
    cols = FEATURE_SETS[feature_set]
    train = features[train_mask].dropna(subset=[c for c in cols if c in LAG_FEATURES])
    model = lgb.LGBMRegressor(**LGBM_PARAMS)
    model.fit(train[cols], train["quantity"], categorical_feature=[c for c in CATEGORICAL if c in cols])
    pred = np.clip(model.predict(features.loc[test_mask, cols]), 0, None)
    if not return_train:
        return pred
    train_pred = np.clip(model.predict(train[cols]), 0, None)
    return pred, train["quantity"].to_numpy(), train_pred
