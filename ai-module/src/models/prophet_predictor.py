"""카페 메뉴별 판매량 예측 (#33).

- 예측 대상: 메뉴 판매량 (menu_id 기준). 재료 수요는 서버가 레시피(menu_recipes)로 환산한다.
- 판매 이력이 COLD_START_DAYS 미만이면 규칙 기반(평균 x 요일 가중치)으로 예측하고
  is_cold_start=True 로 표시한다. 이때 lower_qty / upper_qty 는 None.
- menu_id 는 서버 menus.id 기준으로 출력한다.
  시뮬레이션 데이터는 menu_id 1~10 을 고정으로 쓰므로 menu_mapping.csv
  (store_id, sim_menu_id, server_menu_id)로 서버 menu_id 로 바꾼다.
  서버 sales 데이터로 학습할 때는 매핑 없이 그대로 쓴다.
- 결과는 #58 적재 API(POST /api/v1/forecasts/bulk) 바디로 바꿀 수 있다:
  {"store_id", "model_version": {...}, "items": [{menu_id, ds, predicted_qty, lower_qty, upper_qty, is_cold_start}]}
  요청 1번 = 매장 1개.

실행 (ai-module 폴더에서):
    python src/models/prophet_predictor.py
    python src/models/prophet_predictor.py --menu-mapping config/menu_mapping.example.csv --payload-out data/simulated/payload.json
"""
import argparse
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

import pandas as pd
from prophet import Prophet

# Prophet 학습 로그가 메뉴마다 출력되지 않도록 줄임
logging.getLogger("cmdstanpy").disabled = True

# 콜드스타트 기준: 판매 이력 28일(4주) 미만이면 규칙 기반 예측
COLD_START_DAYS = 28

# 요일 가중치 (월~일, 평균 1.0)
# 출처: 서울시 상권분석서비스(추정매출-서울시) 커피-음료 매출 건수, 최근 4개 분기(2025년 3분기~2026년 2분기) 평균
# 계산: src/features/weekday_weights.py
WEEKDAY_WEIGHTS = [1.01, 1.06, 1.07, 1.08, 1.11, 0.91, 0.76]

# 적재 API 의 model_version.name (서버 model_versions 테이블)
MODEL_NAME = "menu_demand"

OUTPUT_COLUMNS = ["store_id", "menu_id", "ds", "predicted_qty", "lower_qty", "upper_qty", "is_cold_start"]


def to_numeric_qty(val: float) -> Decimal:
    # 팀 DB 규칙: 수량은 numeric(12, 3) 기준에 맞춰 소수점 3자리 Decimal로 변환 (음수는 0)
    return Decimal(str(max(0.0, float(val)))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def load_sales(csv_path: str) -> pd.DataFrame:
    """판매 CSV 로드 (store_id, menu_id, sale_date, quantity). BOM 대응을 위해 utf-8-sig 사용."""
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df["store_id"] = df["store_id"].astype(int)
    df["menu_id"] = df["menu_id"].astype(int)
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    return df


def make_daily_series(df: pd.DataFrame, store_id: int, menu_id: int) -> pd.DataFrame:
    """한 메뉴의 일별 판매량. 판매 기록이 없는 날은 0으로 채운다."""
    target = df[(df["store_id"] == store_id) & (df["menu_id"] == menu_id)]
    daily = target.groupby("sale_date")["quantity"].sum()

    # 첫 판매일 ~ 매장 데이터의 마지막 날까지 빠진 날짜를 0으로 채움
    store_last_date = df.loc[df["store_id"] == store_id, "sale_date"].max()
    full_range = pd.date_range(daily.index.min(), store_last_date, freq="D")
    daily = daily.reindex(full_range, fill_value=0)

    return daily.rename_axis("ds").reset_index(name="y")


def forecast_rule_based(series: pd.DataFrame, days: int) -> pd.DataFrame:
    """콜드스타트용 규칙 기반 예측: 요일 효과를 뺀 평균 x 예측일 요일 가중치."""
    weights = pd.Series(WEEKDAY_WEIGHTS)
    history_weights = weights[series["ds"].dt.day_of_week].to_numpy()
    base = (series["y"] / history_weights).mean()

    last_date = series["ds"].max()
    future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=days, freq="D")
    yhat = base * weights[future_dates.day_of_week].to_numpy()

    return pd.DataFrame({"ds": future_dates, "yhat": yhat, "yhat_lower": None, "yhat_upper": None})


def forecast_prophet(series: pd.DataFrame, days: int) -> pd.DataFrame:
    """판매 이력이 충분할 때 Prophet 예측."""
    model = Prophet(weekly_seasonality=True, daily_seasonality=False)
    model.fit(series)
    future = model.make_future_dataframe(periods=days)
    forecast = model.predict(future)
    return forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]].tail(days)


def forecast_menu(series: pd.DataFrame, days: int) -> tuple[pd.DataFrame, bool]:
    """판매 이력 길이에 따라 규칙 기반 / Prophet 중 선택. (예측 결과, 콜드스타트 여부) 반환."""
    # TODO: 2단계(4~8주) 규칙 예측과 Prophet 가중 평균은 이후 작업
    if len(series) < COLD_START_DAYS:
        return forecast_rule_based(series, days), True
    return forecast_prophet(series, days), False


def load_menu_mapping(mapping_path: str) -> dict[tuple[int, int], int]:
    """menu_mapping.csv (store_id, sim_menu_id, server_menu_id) → {(store_id, sim_menu_id): server_menu_id}."""
    mapping = pd.read_csv(mapping_path, encoding="utf-8-sig")
    return {
        (int(row.store_id), int(row.sim_menu_id)): int(row.server_menu_id)
        for row in mapping.itertuples(index=False)
    }


def apply_menu_mapping(df: pd.DataFrame, mapping_path: str) -> pd.DataFrame:
    """시뮬레이션 menu_id → 서버 menus.id. 매핑이 없는 메뉴가 있으면 에러 (서버에서 400 이 나기 전에 막음)."""
    mapping = load_menu_mapping(mapping_path)
    keys = list(zip(df["store_id"].astype(int), df["menu_id"].astype(int)))
    missing = sorted({k for k in keys if k not in mapping})
    if missing:
        raise ValueError(f"menu_mapping 에 없는 (store_id, sim_menu_id): {missing}")
    mapped = df.copy()
    mapped["menu_id"] = [mapping[k] for k in keys]
    return mapped


def make_model_version(version: Optional[str] = None, metrics: Optional[dict] = None, activate: bool = True) -> dict:
    """적재 API 의 model_version. version 을 안 주면 오늘 날짜(예: 2026.12.03)."""
    now = datetime.now(timezone.utc)
    return {
        "name": MODEL_NAME,
        "version": version or now.strftime("%Y.%m.%d"),
        "algorithm": "prophet",
        "metrics": metrics or {},
        "trained_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "activate": activate,
    }


def _to_json_number(val) -> Optional[float]:
    # Decimal 은 JSON 으로 바로 못 보내서 float 로 변환 (이미 소수 3자리로 맞춰져 있음)
    return None if val is None or pd.isna(val) else float(val)


def to_bulk_payloads(forecast_df: pd.DataFrame, model_version: dict) -> list[dict]:
    """run_forecast 결과 → 매장별 적재 바디 목록. 요청 1번 = 매장 1개."""
    payloads = []
    for store_id, store_df in forecast_df.groupby("store_id"):
        items = [
            {
                "menu_id": int(row.menu_id),
                "ds": str(row.ds),
                "predicted_qty": _to_json_number(row.predicted_qty),
                "lower_qty": _to_json_number(row.lower_qty),
                "upper_qty": _to_json_number(row.upper_qty),
                "is_cold_start": bool(row.is_cold_start),
            }
            for row in store_df.itertuples(index=False)
        ]
        payloads.append({"store_id": int(store_id), "model_version": model_version, "items": items})
    return payloads


def run_forecast(
    csv_path: str,
    store_id: int,
    menu_id: Optional[int] = None,
    days: int = 7,
    output_path: Optional[str] = None,
    menu_mapping_path: Optional[str] = None,
) -> pd.DataFrame:
    """매장의 메뉴별 향후 days일 판매량 예측. menu_id 를 주면 그 메뉴만 예측한다.

    menu_mapping_path 를 주면 출력 menu_id 를 서버 menus.id 로 바꾼다 (시뮬레이션 데이터용).
    """
    df = load_sales(csv_path)
    store_id = int(store_id)

    store_df = df[df["store_id"] == store_id]
    if store_df.empty:
        raise ValueError(f"데이터가 없습니다: store_id={store_id}")

    menu_ids = [int(menu_id)] if menu_id is not None else sorted(store_df["menu_id"].unique())

    results = []
    for mid in menu_ids:
        series = make_daily_series(df, store_id, mid)
        if series.empty:
            raise ValueError(f"데이터가 없습니다: store_id={store_id}, menu_id={mid}")

        forecast, is_cold_start = forecast_menu(series, days)
        result = pd.DataFrame({
            "store_id": store_id,
            "menu_id": int(mid),
            "ds": pd.to_datetime(forecast["ds"]).dt.strftime("%Y-%m-%d").to_numpy(),
            "predicted_qty": forecast["yhat"].apply(to_numeric_qty).to_numpy(),
            "lower_qty": [None if pd.isna(v) else to_numeric_qty(v) for v in forecast["yhat_lower"]],
            "upper_qty": [None if pd.isna(v) else to_numeric_qty(v) for v in forecast["yhat_upper"]],
            "is_cold_start": is_cold_start,
        })
        results.append(result)

    final_df = pd.concat(results, ignore_index=True)[OUTPUT_COLUMNS]
    if menu_mapping_path:
        final_df = apply_menu_mapping(final_df, menu_mapping_path)

    # 출력 CSV 저장 시 BOM 제거 (순수 utf-8 사용)
    if output_path:
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        final_df.to_csv(out_file, index=False, encoding="utf-8")

    return final_df


def main() -> None:
    parser = argparse.ArgumentParser(description="카페 메뉴별 판매량 예측")
    parser.add_argument("--csv", type=str, default="data/simulated/sales.csv", help="판매 CSV 경로")
    parser.add_argument("--store-id", type=int, default=1, help="매장 ID")
    parser.add_argument("--menu-id", type=int, default=None, help="특정 메뉴만 예측 (생략하면 전체 메뉴)")
    parser.add_argument("--days", type=int, default=7, help="예측 일수")
    parser.add_argument("--output", type=str, default="data/simulated/forecast.csv", help="결과 CSV 저장 경로")
    parser.add_argument("--menu-mapping", type=str, default=None, help="시뮬레이션 menu_id → 서버 menu_id 매핑 CSV")
    parser.add_argument("--payload-out", type=str, default=None, help="적재 API 바디(JSON) 저장 경로")
    args = parser.parse_args()

    predictions = run_forecast(
        args.csv, args.store_id, args.menu_id, args.days, args.output, menu_mapping_path=args.menu_mapping
    )
    print(f"=== [OrderFit AI] 매장 {args.store_id} 향후 {args.days}일 메뉴별 예상 판매량 ===")
    print(predictions.to_string(index=False))

    if args.payload_out:
        payloads = to_bulk_payloads(predictions, make_model_version())
        out_file = Path(args.payload_out)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(json.dumps(payloads, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\n적재 바디 저장: {out_file.resolve()} (매장 {len(payloads)}개)")


if __name__ == "__main__":
    main()
    