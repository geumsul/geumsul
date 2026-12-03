"""데모 매장 7일 예측 → 서버 적재 바디(JSON) (#89, #91 연결).

흐름
1. 아티제 소분류 형식 가상 매장 판매 데이터(src/simulation/artisee_like_sales.py)로 글로벌 LightGBM 학습
   - 피처: 비교 실험(#89)에서 가장 좋았던 "calendar" 세트 (최근 판매량 없이 달력·매장·분류)
   - 예측 구간: 같은 피처로 분위수(10%, 90%) 모델을 따로 학습해 lower_qty / upper_qty
2. 데모 매장(store_id=1)의 내일부터 days 일 예측
3. 소분류 이름 → 서버 menu_id (config/demo_menu_ids.csv, 서버 GET /api/v1/menus 기준)
4. 같은 모델을 롤링 백테스트(7일 x 4번, #89 와 같은 방식)로 평가해 WAPE·MAE 를 model_version.metrics 에 넣음
5. 승범님 스크립트(server/scripts/run_forecast_pipeline.py)가 읽는 파일로 저장
   - JSON (기본): 적재 바디 {"model_version": {...metrics}, "items": [...]}. store_id 는 스크립트가 로그인한 매장으로 채움
   - CSV (확인용): menu_id, ds, predicted_qty, lower_qty, upper_qty, is_cold_start

실행 (ai-module 폴더에서):
    python src/simulation/artisee_like_sales.py
    python -m src.models.predict_demo --menu-ids config/demo_menu_ids.csv
그다음 server/ 폴더에서:
    python -m scripts.run_forecast_pipeline --file ../ai-module/data/simulated/demo_forecast.json
"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from src.models.evaluation import backtest_cutoffs, score
from src.models.global_lgbm import CATEGORICAL, FEATURE_SETS, LGBM_PARAMS, fit_predict, make_features

KST = timezone(timedelta(hours=9))
FEATURE_SET = "calendar"  # 비교 실험에서 가장 좋았던 세트
DEMO_STORE_ID = 1         # 가상 데이터에서 데모 매장과 같은 규모인 매장
QUANTILES = {"lower_qty": 0.1, "upper_qty": 0.9}
MODEL_NAME = "menu_demand"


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


def predict(daily: pd.DataFrame, store_id: int, days: int) -> pd.DataFrame:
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


def evaluate(daily: pd.DataFrame, n_folds: int = 4, horizon: int = 7) -> dict:
    """데모와 같은 모델·피처를 롤링 백테스트로 평가 → {"wape", "mae", "rmse"} (모든 가상 매장 기준)."""
    features = make_features(daily.assign(sale_date=pd.to_datetime(daily["sale_date"])), "category")
    dates = features["sale_date"]
    actual, pred = [], []
    for cutoff in backtest_cutoffs(dates, n_folds, horizon):
        train_mask = dates <= cutoff
        test_mask = (dates > cutoff) & (dates <= cutoff + pd.Timedelta(days=horizon))
        pred.append(fit_predict(features, train_mask, test_mask, FEATURE_SET))
        actual.append(features.loc[test_mask, "quantity"].to_numpy())
    metrics = score(np.concatenate(actual), np.concatenate(pred))
    return {k: round(v, 4) for k, v in metrics.items()}


def to_payload(rows: pd.DataFrame, metrics: dict) -> dict:
    """서버 적재 바디 (POST /api/v1/forecasts/bulk). store_id 는 파이프라인 스크립트가 로그인한 매장으로 채운다."""
    now = datetime.now(timezone.utc)
    return {
        "model_version": {
            "name": MODEL_NAME,
            "version": now.astimezone(KST).strftime("%Y.%m.%d"),
            "algorithm": "lightgbm",
            "metrics": metrics,
            "trained_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "activate": True,
        },
        "items": [
            {
                "menu_id": int(row.menu_id),
                "ds": row.ds,
                "predicted_qty": float(row.predicted_qty),
                "lower_qty": float(row.lower_qty),
                "upper_qty": float(row.upper_qty),
                "is_cold_start": False,
            }
            for row in rows.itertuples(index=False)
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="데모 매장 7일 예측 → 서버 적재 바디(JSON)")
    parser.add_argument("--data", type=str, default="data/simulated/artisee_like_daily.csv", help="학습 데이터 (일별)")
    parser.add_argument("--menu-ids", type=str, default="config/demo_menu_ids.csv", help="소분류 → 서버 menu_id")
    parser.add_argument("--days", type=int, default=7, help="예측 일수")
    parser.add_argument("--out", type=str, default="data/simulated/demo_forecast.json", help="적재 바디 JSON")
    parser.add_argument("--out-csv", type=str, default="data/simulated/demo_forecast.csv", help="확인용 CSV")
    args = parser.parse_args()

    daily = pd.read_csv(args.data, encoding="utf-8-sig")
    result = predict(daily, DEMO_STORE_ID, args.days)
    rows = to_server_csv(result, load_menu_ids(args.menu_ids), Path(args.out_csv))

    metrics = evaluate(daily)
    payload = to_payload(rows, metrics)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"=== [OrderFit AI] 데모 매장 {args.days}일 예측 (글로벌 LightGBM, {FEATURE_SET}) ===")
    print(rows.to_string(index=False))
    print(f"\n백테스트 (7일 x 4번): WAPE {metrics['wape']}, MAE {metrics['mae']}, RMSE {metrics['rmse']}")
    print(f"적재 바디 저장: {out.resolve()} ({len(rows)}건, model_version {payload['model_version']['version']})")


if __name__ == "__main__":
    main()
