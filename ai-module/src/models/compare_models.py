"""모델 비교 실험: 매장별 Prophet(기준선) vs 글로벌 LightGBM (#89).

같은 롤링 백테스트(7일 예측 x n_folds)로 아래 모델을 비교한다.
    naive_lag7          : 지난주 같은 요일 판매량 그대로 (가장 단순한 기준)
    prophet_per_series  : 매장 x 분류마다 Prophet 을 따로 학습 (기준선)
    lgbm_calendar       : 글로벌 LightGBM, 달력 피처만
    lgbm_calendar+lag   : 글로벌 LightGBM, 달력 + 최근 판매량 피처

결과: reports/model_comparison/<dataset>/ 에 summary.md, metrics.csv, predictions.csv, wape_by_model.png,
      model_metrics.json (#107 형식, 서버 model_versions.metrics 에 그대로 넣는 값)

실행 (ai-module 폴더에서):
    python -m src.models.compare_models                      # Maven (매장 3곳), 분류 단위
    python -m src.models.compare_models --dataset vending    # 자판기 실데이터로 재확인
    python -m src.models.compare_models --skip-prophet       # LightGBM 만 빠르게 확인
"""
import argparse
import json
import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.ingestion.cafe_sales import load_french_bakery, load_kaggle_coffee_sales, load_maven_coffee_shop, to_daily
from src.models.evaluation import backtest_cutoffs, score, split_by_cutoff
from src.features.external import add_external_features
from src.models.global_lgbm import FEATURE_SETS, fit_predict, make_features

logging.getLogger("cmdstanpy").disabled = True

DATASETS = {
    "maven": ("data/external/maven_coffee_shop", load_maven_coffee_shop),
    "vending": ("data/external/kaggle_coffee_sales", load_kaggle_coffee_sales),
    "french_bakery": ("data/external/french_bakery", load_french_bakery),  # 실제 매장 1곳, 21개월
}
MIN_HISTORY_DAYS = 90  # 이보다 짧은 매장은 제외 (예: 자판기 index_2 는 41일)

# 비교 실험 모델 → 서버 model_versions.name (#104, #107)
SERVER_MODEL_NAMES = {
    "prophet_per_series": "menu_demand",               # Prophet 기준선 (#72)
    "lgbm_calendar": "menu_demand_lgbm_global",        # 글로벌 LightGBM (서비스 모델)
    "naive_lag7": "menu_demand_naive_lag7",            # 지난주 같은 요일 (기준선, 지표만 등록 #181)
}
BACKTEST_SAMPLE_MAX = 60  # #107: backtest_sample 최대 60개


def to_md(df: pd.DataFrame) -> str:
    """DataFrame → 마크다운 표 (추가 패키지 없이)."""
    header = "| " + " | ".join([str(df.index.name or "")] + [str(c) for c in df.columns]) + " |"
    sep = "|" + "---|" * (len(df.columns) + 1)
    rows = ["| " + " | ".join([str(i)] + [str(v) for v in row]) + " |" for i, row in zip(df.index, df.values)]
    return "\n".join([header, sep, *rows])


def predict_naive(daily: pd.DataFrame, test: pd.DataFrame, level: str) -> np.ndarray:
    """지난주 같은 요일 판매량."""
    lookup = daily.set_index(["store_id", level, "sale_date"])["quantity"]
    keys = zip(test["store_id"], test[level], test["sale_date"] - pd.Timedelta(days=7))
    return np.array([lookup.get(k, 0) for k in keys], dtype=float)


def predict_prophet(train: pd.DataFrame, test: pd.DataFrame, level: str, return_train: bool = False):
    """매장 x 분류마다 Prophet 을 따로 학습해서 예측 (매장별 모델 = 기준선).

    return_train=True 면 (검증 예측, 학습 실제값, 학습 예측) 을 돌려준다 → fold 별 학습 오차용.
    """
    from prophet import Prophet

    preds = pd.Series(0.0, index=test.index)
    train_actual, train_pred = [], []
    for (store_id, item), series in train.groupby(["store_id", level]):
        target = test[(test["store_id"] == store_id) & (test[level] == item)]
        if target.empty:
            continue
        model = Prophet(weekly_seasonality=True, daily_seasonality=False, yearly_seasonality=False)
        history = series.rename(columns={"sale_date": "ds", "quantity": "y"})[["ds", "y"]]
        model.fit(history)
        forecast = model.predict(target.rename(columns={"sale_date": "ds"})[["ds"]])
        preds.loc[target.index] = np.clip(forecast["yhat"].to_numpy(), 0, None)
        if return_train:
            fitted = model.predict(history[["ds"]])
            train_actual.append(history["y"].to_numpy())
            train_pred.append(np.clip(fitted["yhat"].to_numpy(), 0, None))
    if not return_train:
        return preds.to_numpy()
    return preds.to_numpy(), np.concatenate(train_actual), np.concatenate(train_pred)


def run(dataset: str, level: str, n_folds: int, horizon: int, skip_prophet: bool) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """롤링 백테스트. (검증 예측 행, fold 별 학습 오차, 데이터 날짜) 를 돌려준다."""
    data_dir, loader = DATASETS[dataset]
    daily = to_daily(loader(data_dir), level=level)
    daily["sale_date"] = pd.to_datetime(daily["sale_date"])

    history = daily.groupby("store_id")["sale_date"].nunique()
    daily = daily[daily["store_id"].isin(history[history >= MIN_HISTORY_DAYS].index)].reset_index(drop=True)
    daily = add_external_features(daily, dataset)  # #139 공휴일·날씨 (지역을 아는 데이터셋만)

    features = make_features(daily, level)  # item = level 컬럼
    feat_dates = features["sale_date"]

    rows, train_rows = [], []
    for fold, cutoff in enumerate(backtest_cutoffs(daily["sale_date"], n_folds, horizon), start=1):
        train, test = split_by_cutoff(daily, cutoff, horizon)
        print(f"[fold {fold}] 학습 ~{cutoff.date()} / 검증 {test['sale_date'].min().date()} ~ {test['sale_date'].max().date()}")

        preds = {"naive_lag7": predict_naive(daily, test, level)}
        if not skip_prophet:
            pred, tr_actual, tr_pred = predict_prophet(train, test, level, return_train=True)
            preds["prophet_per_series"] = pred
            train_rows.append({"model": "prophet_per_series", "fold": fold, **_train_score(tr_actual, tr_pred)})

        train_mask = feat_dates <= cutoff
        test_mask = (feat_dates > cutoff) & (feat_dates <= cutoff + pd.Timedelta(days=horizon))
        test_order = features.loc[test_mask, ["store_id", "item", "sale_date"]].astype({"store_id": int, "item": str})
        for name, cols in FEATURE_SETS.items():
            if any(c not in features.columns for c in cols):
                continue  # #139 이 데이터셋에 없는 피처 (예: 자판기는 위치를 몰라 공휴일·날씨 없음)
            test_pred, tr_actual, tr_pred = fit_predict(features, train_mask, test_mask, name, return_train=True)
            train_rows.append({"model": f"lgbm_{name}", "fold": fold, **_train_score(tr_actual, tr_pred)})
            pred = pd.Series(test_pred, index=pd.MultiIndex.from_frame(test_order))
            keys = pd.MultiIndex.from_frame(test[["store_id", level, "sale_date"]].astype({"store_id": int, level: str}))
            preds[f"lgbm_{name}"] = pred.reindex(keys).to_numpy()

        for model_name, pred in preds.items():
            rows.append(pd.DataFrame({
                "model": model_name, "fold": fold, "store_id": test["store_id"].to_numpy(),
                "item": test[level].to_numpy(), "sale_date": test["sale_date"].to_numpy(),
                "actual": test["quantity"].to_numpy(), "pred": pred,
            }))
    return pd.concat(rows, ignore_index=True), pd.DataFrame(train_rows), daily["sale_date"]


def _train_score(actual, pred) -> dict:
    result = score(actual, pred)
    return {"train_wape": result["wape"], "train_mae": result["mae"]}


def build_model_metrics(results: pd.DataFrame, train_scores: pd.DataFrame, dates: pd.Series, dataset: str) -> dict:
    """서버에 보낼 모델별 metrics (#107 형식).

    dataset, wape, mae, rmse, train_period(첫 fold 학습 기간), test_period(전체 검증 기간),
    backtest_sample(날짜별 전체 판매량 합계의 실제·예측, 최대 60개), folds(fold 별 학습/검증 오차)
    """
    test_dates = pd.to_datetime(results["sale_date"])
    first_cutoff = test_dates.min() - pd.Timedelta(days=1)
    metrics_by_model = {}
    for model, server_name in SERVER_MODEL_NAMES.items():
        part = results[results["model"] == model]
        if part.empty:
            continue
        overall = score(part["actual"], part["pred"])
        daily_total = part.groupby("sale_date")[["actual", "pred"]].sum().tail(BACKTEST_SAMPLE_MAX)
        folds = []
        for fold, fold_part in part.groupby("fold"):
            test_score = score(fold_part["actual"], fold_part["pred"])
            match = train_scores[(train_scores["model"] == model) & (train_scores["fold"] == fold)]
            # naive_lag7 은 학습 단계가 없어 학습 오차가 없다 → null (#181)
            train_wape = round(float(match["train_wape"].iloc[0]), 4) if not match.empty else None
            train_mae = round(float(match["train_mae"].iloc[0]), 3) if not match.empty else None
            folds.append({
                "fold": int(fold),
                "train_wape": train_wape,
                "test_wape": round(test_score["wape"], 4),
                "train_mae": train_mae,
                "test_mae": round(test_score["mae"], 3),
            })
        metrics_by_model[server_name] = {
            "dataset": dataset,
            "wape": round(overall["wape"], 4),
            "mae": round(overall["mae"], 3),
            "rmse": round(overall["rmse"], 3),
            "train_period": {"from": str(pd.to_datetime(dates).min().date()), "to": str(first_cutoff.date())},
            "test_period": {"from": str(test_dates.min().date()), "to": str(test_dates.max().date())},
            "backtest_sample": [
                {"ds": str(pd.Timestamp(ds).date()), "actual": round(float(r.actual), 1), "pred": round(float(r.pred), 1)}
                for ds, r in daily_total.iterrows()
            ],
            "folds": folds,
        }
    return metrics_by_model


def summarize(results: pd.DataFrame, out_dir: Path, dataset: str, level: str) -> str:
    overall = pd.DataFrame({m: score(g["actual"], g["pred"]) for m, g in results.groupby("model")}).T
    overall = overall.sort_values("wape").round(3)
    overall.index.name = "model"

    by_store = results.groupby(["model", "store_id"]).apply(lambda g: score(g["actual"], g["pred"])["wape"])
    by_store = by_store.unstack().round(3)
    by_item = results.groupby(["model", "item"]).apply(lambda g: score(g["actual"], g["pred"])["wape"])
    by_item = by_item.unstack().round(3)

    overall.to_csv(out_dir / "metrics.csv")
    results.to_csv(out_dir / "predictions.csv", index=False)

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(overall.index[::-1], overall["wape"][::-1], color="#1f77b4")
    ax.set_xlabel("WAPE (lower is better)")
    ax.set_title(f"Model comparison - {dataset}, {level}, {results['fold'].nunique()} folds x 7 days")
    fig.tight_layout()
    fig.savefig(out_dir / "wape_by_model.png", dpi=120)
    plt.close(fig)

    lines = [
        f"# 모델 비교 결과 ({dataset}, 예측 단위: {level})",
        "",
        f"- 롤링 백테스트: 7일 예측 x {results['fold'].nunique()}번, 매 fold 마다 그 시점까지 데이터로 재학습",
        "- 주 지표 WAPE = sum|실제-예측| / sum(실제), 낮을수록 좋음",
        "",
        "## 전체",
        to_md(overall),
        "",
        "## 매장별 WAPE",
        to_md(by_store),
        "",
        "## 분류별 WAPE",
        to_md(by_item),
        "",
        "그래프: wape_by_model.png",
    ]
    text = "\n".join(lines)
    (out_dir / "summary.md").write_text(text + "\n", encoding="utf-8")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="매장별 Prophet vs 글로벌 LightGBM 비교")
    parser.add_argument("--dataset", choices=list(DATASETS), default="maven")
    parser.add_argument("--level", choices=["category", "menu_name"], default="category", help="예측 단위")
    parser.add_argument("--folds", type=int, default=4, help="백테스트 횟수 (주 단위)")
    parser.add_argument("--horizon", type=int, default=7, help="예측 일수")
    parser.add_argument("--skip-prophet", action="store_true", help="Prophet 기준선 생략 (빠른 확인용)")
    parser.add_argument("--out-dir", type=str, default="reports/model_comparison")
    args = parser.parse_args()

    out_dir = Path(args.out_dir) / args.dataset
    out_dir.mkdir(parents=True, exist_ok=True)

    results, train_scores, dates = run(args.dataset, args.level, args.folds, args.horizon, args.skip_prophet)
    print()
    print(summarize(results, out_dir, args.dataset, args.level))

    model_metrics = build_model_metrics(results, train_scores, dates, args.dataset)
    (out_dir / "model_metrics.json").write_text(json.dumps(model_metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n서버용 metrics (#107 형식): {out_dir / 'model_metrics.json'} ({', '.join(model_metrics)})")
    print(f"\n저장 위치: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
