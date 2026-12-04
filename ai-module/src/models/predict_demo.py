"""데모 매장 7일 예측 → 서버 적재 바디(JSON) (#89, #107 두 모델 적재).

두 모델을 같은 데모 매장에 대해 예측해서 각각 적재한다 → 예측 성능 화면(#108)에서 비교.
    --model lgbm    : 글로벌 LightGBM, 서버 이름 menu_demand_lgbm_global (서비스 모델)
    --model prophet : 소분류마다 Prophet, 서버 이름 menu_demand (기준선, #72)

흐름
1. 아티제 소분류 형식 가상 매장 판매 데이터(src/simulation/artisee_like_sales.py)로 학습
   - LightGBM: 모든 가상 매장 x 소분류를 하나로 학습, "calendar" 피처, 예측 구간은 분위수(10%, 90%) 모델
   - Prophet : 데모 매장 소분류마다 따로 학습, 예측 구간은 Prophet 의 yhat_lower / yhat_upper
2. 데모 매장(store_id=1)의 오늘부터 days 일 예측 → 소분류 이름을 서버 menu_id 로 (config/demo_menu_ids.csv)
3. metrics 는 Maven 비교 실험 결과(#107 형식)를 붙인다
   - reports/model_comparison/maven/model_metrics.json (python -m src.models.compare_models 가 만듦)
   - 가상 데이터 점수가 아니라 실제 비교 실험 점수를 보여주기 위해서
4. 승범님 스크립트(server/scripts/run_forecast_pipeline.py)가 읽는 JSON 으로 저장 (store_id 는 스크립트가 채움)

실행 (ai-module 폴더에서):
    python -m src.models.compare_models                 # model_metrics.json 만들기 (한 번)
    python src/simulation/artisee_like_sales.py         # 적재하는 날마다 (어제까지 데이터)
    python -m src.models.predict_demo --model lgbm
    python -m src.models.predict_demo --model prophet
그다음 server/ 폴더에서:
    python -m scripts.run_forecast_pipeline --file ../ai-module/data/simulated/demo_forecast_lgbm.json
    python -m scripts.run_forecast_pipeline --file ../ai-module/data/simulated/demo_forecast_prophet.json
"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from src.models.global_lgbm import CATEGORICAL, FEATURE_SETS, LGBM_PARAMS, make_features
from src.models.prophet_predictor import make_model_version, to_bulk_payloads  # #72 적재 바디 변환 함수 재사용

KST = timezone(timedelta(hours=9))
FEATURE_SET = "calendar"  # 비교 실험에서 가장 좋았던 세트
DEMO_STORE_ID = 1         # 가상 데이터에서 데모 매장과 같은 규모인 매장
QUANTILES = {"lower_qty": 0.1, "upper_qty": 0.9}
# --model → (서버 model_versions.name, algorithm). Prophet 은 #72 와 같은 이름 그대로
MODELS = {
    "lgbm": ("menu_demand_lgbm_global", "lightgbm"),
    "prophet": ("menu_demand", "prophet"),
}


def to_qty(val: float) -> str:
    # 서버 규칙: 수량은 소수 3자리, 음수 금지
    return str(Decimal(str(max(0.0, float(val)))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def load_menu_ids(path: str) -> dict[str, int]:
    """demo_menu_ids.csv (menu_name, menu_id) → {소분류 이름: 서버 menu_id}."""
    table = pd.read_csv(path, encoding="utf-8-sig")
    return {str(row.menu_name).strip(): int(row.menu_id) for row in table.itertuples(index=False)}


def build_future(daily: pd.DataFrame, store_id: int, start, days: int) -> pd.DataFrame:
    """예측할 날짜 행 (판매량은 비워둠). 학습 데이터와 붙여서 같은 방식으로 피처를 만든다."""
    dates = pd.date_range(start, periods=days, freq="D")
    items = daily.loc[daily["store_id"] == store_id, "category"].unique()
    grid = pd.MultiIndex.from_product([[store_id], items, dates], names=["store_id", "category", "sale_date"])
    return grid.to_frame(index=False).assign(quantity=np.nan)


def predict_lgbm(daily: pd.DataFrame, store_id: int, days: int) -> pd.DataFrame:
    """글로벌 LightGBM: 모든 가상 매장 x 소분류를 한 모델로 학습해서 데모 매장 예측."""
    daily = daily.copy()
    daily["sale_date"] = pd.to_datetime(daily["sale_date"])
    start = daily["sale_date"].max() + pd.Timedelta(days=1)
    future = build_future(daily, store_id, start, days)

    features = make_features(pd.concat([daily, future], ignore_index=True), "category")
    train_mask = features["quantity"].notna()
    test_mask = ~train_mask
    cols = FEATURE_SETS[FEATURE_SET]
    cat_cols = [c for c in CATEGORICAL if c in cols]
    train = features[train_mask]

    result = features.loc[test_mask, ["item", "sale_date"]].copy()
    model = lgb.LGBMRegressor(**LGBM_PARAMS)
    model.fit(train[cols], train["quantity"], categorical_feature=cat_cols)
    result["predicted"] = np.clip(model.predict(features.loc[test_mask, cols]), 0, None)

    for name, alpha in QUANTILES.items():
        params = {**LGBM_PARAMS, "objective": "quantile", "alpha": alpha}
        q_model = lgb.LGBMRegressor(**params)
        q_model.fit(train[cols], train["quantity"], categorical_feature=cat_cols)
        result[name] = np.clip(q_model.predict(features.loc[test_mask, cols]), 0, None)

    # 서버 검증: lower_qty <= predicted_qty <= upper_qty
    result["lower_qty"] = np.minimum(result["lower_qty"], result["predicted"])
    result["upper_qty"] = np.maximum(result["upper_qty"], result["predicted"])
    return result.rename(columns={"item": "category"})


def predict_prophet(daily: pd.DataFrame, store_id: int, days: int) -> pd.DataFrame:
    """Prophet 기준선: 데모 매장 소분류마다 따로 학습해서 예측 (#89 비교 실험의 prophet_per_series 와 같은 설정)."""
    import logging

    from prophet import Prophet

    logging.getLogger("cmdstanpy").disabled = True
    daily = daily.copy()
    daily["sale_date"] = pd.to_datetime(daily["sale_date"])
    store = daily[daily["store_id"] == store_id]

    results = []
    for category, series in store.groupby("category"):
        model = Prophet(weekly_seasonality=True, daily_seasonality=False, yearly_seasonality=False)
        model.fit(series.rename(columns={"sale_date": "ds", "quantity": "y"})[["ds", "y"]])
        future = model.make_future_dataframe(periods=days).tail(days)
        forecast = model.predict(future)
        results.append(pd.DataFrame({
            "category": category,
            "sale_date": forecast["ds"].to_numpy(),
            "predicted": np.clip(forecast["yhat"].to_numpy(), 0, None),
            "lower_qty": np.clip(forecast["yhat_lower"].to_numpy(), 0, None),
            "upper_qty": np.clip(forecast["yhat_upper"].to_numpy(), 0, None),
        }))
    result = pd.concat(results, ignore_index=True)
    result["sale_date"] = pd.to_datetime(result["sale_date"])
    # 서버 검증: lower_qty <= predicted_qty <= upper_qty
    result["lower_qty"] = np.minimum(result["lower_qty"], result["predicted"])
    result["upper_qty"] = np.maximum(result["upper_qty"], result["predicted"])
    return result


def to_server_csv(result: pd.DataFrame, menu_ids: dict[str, int], out_path: Path) -> pd.DataFrame:
    """소분류 → 서버 menu_id. 매핑에 없는 소분류가 있으면 에러 (서버 400 전에 막음)."""
    names = result["category"].astype(str)
    missing = sorted(set(names) - set(menu_ids))
    if missing:
        raise ValueError(f"demo_menu_ids 에 없는 소분류: {missing}")
    rows = pd.DataFrame({
        "menu_id": names.map(menu_ids).to_numpy(),
        "ds": result["sale_date"].dt.strftime("%Y-%m-%d").to_numpy(),
        "predicted_qty": result["predicted"].map(to_qty).to_numpy(),
        "lower_qty": result["lower_qty"].map(to_qty).to_numpy(),
        "upper_qty": result["upper_qty"].map(to_qty).to_numpy(),
        "is_cold_start": "false",
    }).sort_values(["menu_id", "ds"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(out_path, index=False, encoding="utf-8")
    return rows


def load_metrics(path: str, server_name: str) -> dict:
    """Maven 비교 실험 결과(#107 형식) 중 이 모델의 metrics."""
    file = Path(path)
    if not file.exists():
        raise FileNotFoundError(f"{path} 가 없습니다. 먼저 python -m src.models.compare_models 를 실행하세요.")
    metrics = json.loads(file.read_text(encoding="utf-8"))
    if server_name not in metrics:
        raise ValueError(f"{path} 에 {server_name} metrics 가 없습니다. (--skip-prophet 없이 다시 실행하세요)")
    return metrics[server_name]


def to_payload(rows: pd.DataFrame, metrics: dict, server_name: str, algorithm: str) -> dict:
    """서버 적재 바디 (POST /api/v1/forecasts/bulk). #72 의 make_model_version / to_bulk_payloads 를 그대로 쓰고,
    모델 이름·알고리즘만 바꾼다 (#72 코드는 수정하지 않음).

    store_id 는 빼고 보낸다 → 파이프라인 스크립트가 로그인한 사장님 매장으로 채운다.
    (학습용 가상 매장 번호와 서버 데모 매장 번호가 달라서, 넣으면 스크립트가 적재를 멈춘다)
    """
    version = datetime.now(KST).strftime("%Y.%m.%d")
    model_version = make_model_version(version=version, metrics=metrics)
    model_version.update(name=server_name, algorithm=algorithm)
    forecast_df = rows.assign(store_id=DEMO_STORE_ID, is_cold_start=False)
    payload = to_bulk_payloads(forecast_df, model_version)[0]
    payload.pop("store_id")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="데모 매장 7일 예측 → 서버 적재 바디(JSON)")
    parser.add_argument("--model", choices=list(MODELS), default="lgbm", help="lgbm (서비스 모델) / prophet (기준선)")
    parser.add_argument("--data", type=str, default="data/simulated/artisee_like_daily.csv", help="학습 데이터 (일별)")
    parser.add_argument("--menu-ids", type=str, default="config/demo_menu_ids.csv", help="소분류 → 서버 menu_id")
    parser.add_argument("--metrics", type=str, default="reports/model_comparison/maven/model_metrics.json",
                        help="Maven 비교 실험 metrics (#107 형식)")
    parser.add_argument("--days", type=int, default=7, help="예측 일수")
    args = parser.parse_args()

    server_name, algorithm = MODELS[args.model]
    metrics = load_metrics(args.metrics, server_name)

    daily = pd.read_csv(args.data, encoding="utf-8-sig")
    predict = predict_lgbm if args.model == "lgbm" else predict_prophet
    result = predict(daily, DEMO_STORE_ID, args.days)
    rows = to_server_csv(result, load_menu_ids(args.menu_ids), Path(f"data/simulated/demo_forecast_{args.model}.csv"))

    payload = to_payload(rows, metrics, server_name, algorithm)
    out = Path(f"data/simulated/demo_forecast_{args.model}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"=== [OrderFit AI] 데모 매장 {args.days}일 예측 ({server_name}, {algorithm}) ===")
    print(rows.to_string(index=False))
    print(f"\nmetrics ({metrics['dataset']} 비교 실험): WAPE {metrics['wape']}, MAE {metrics['mae']}, fold {len(metrics['folds'])}개, "
          f"backtest_sample {len(metrics['backtest_sample'])}개")
    print(f"적재 바디 저장: {out.resolve()} ({len(rows)}건, model_version {payload['model_version']['version']})")


if __name__ == "__main__":
    main()
