from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import pandas as pd
from prophet import Prophet


def to_numeric_qty(val: float) -> Decimal:
    return Decimal(str(max(0.0, val))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def run_forecast(
    csv_path: str,
    store_id: int,
    product_id: int,
    days: int = 7,
    output_path: str | None = None,
) -> pd.DataFrame:
    # 1. ?? CSV ?? (BOM ?? ??? ?? utf-8-sig ??)
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df["store_id"] = df["store_id"].astype(int)
    df["product_id"] = df["product_id"].astype(int)

    # 2. ?? ?? ? ?? ???
    target_df = df[(df["store_id"] == int(store_id)) & (df["product_id"] == int(product_id))].copy()
    if target_df.empty:
        raise ValueError(f"???? ????: store_id={store_id}, product_id={product_id}")

    # 3. Prophet ?? ??(ds, y)?? ??
    prophet_df = target_df[["sale_date", "quantity"]].rename(
        columns={"sale_date": "ds", "quantity": "y"}
    )

    # 4. ?? ?? ? ??
    model = Prophet(weekly_seasonality=True, daily_seasonality=False)
    model.fit(prophet_df)

    # 5. ?? days? ?? ??
    future = model.make_future_dataframe(periods=days)
    forecast = model.predict(future)

    # 6. ?? ?? ?? (product_id ?? ?? ? numeric(12, 3) ?? ??)
    result = forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]].tail(days).copy()
    result["store_id"] = int(store_id)
    result["product_id"] = int(product_id)
    result["ds"] = pd.to_datetime(result["ds"]).dt.strftime("%Y-%m-%d")
    result["predicted_qty"] = result["yhat"].apply(to_numeric_qty)
    result["lower_qty"] = result["yhat_lower"].apply(to_numeric_qty)
    result["upper_qty"] = result["yhat_upper"].apply(to_numeric_qty)

    final_df = result[["store_id", "product_id", "ds", "predicted_qty", "lower_qty", "upper_qty"]]

    # 7. ?? CSV ?? ? BOM ?? (?? utf-8 ??)
    if output_path:
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        final_df.to_csv(out_file, index=False, encoding="utf-8")

    return final_df


if __name__ == "__main__":
    predictions = run_forecast(
        csv_path="data/raw/sample_sales.csv",
        store_id=1,
        product_id=101,
        days=7,
        output_path="data/processed/sample_forecast.csv",
    )
    print("=== [OrderFit AI] ?? 7? ?? ??? ===")
    print(predictions.to_string(index=False))
