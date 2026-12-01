from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import pandas as pd
from prophet import Prophet


def to_numeric_qty(val: float) -> Decimal:
    # 팀 DB 규칙: 수량은 numeric(12, 3) 기준에 맞춰 소수점 3자리 Decimal로 변환
    return Decimal(str(max(0.0, val))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def run_forecast(
    csv_path: str,
    store_id: int,
    product_id: int,
    days: int = 7,
    output_path: str | None = None,
) -> pd.DataFrame:
    # 1. 판매 CSV 로드 (BOM 자동 제거를 위해 utf-8-sig 사용)
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df["store_id"] = df["store_id"].astype(int)
    df["product_id"] = df["product_id"].astype(int)

    # 2. 특정 매장 및 상품 필터링
    target_df = df[(df["store_id"] == int(store_id)) & (df["product_id"] == int(product_id))].copy()
    if target_df.empty:
        raise ValueError(f"데이터가 없습니다: store_id={store_id}, product_id={product_id}")

    # 3. Prophet 입력 규격(ds, y)으로 변환
    prophet_df = target_df[["sale_date", "quantity"]].rename(
        columns={"sale_date": "ds", "quantity": "y"}
    )

    # 4. 모델 생성 및 학습
    model = Prophet(weekly_seasonality=True, daily_seasonality=False)
    model.fit(prophet_df)

    # 5. 향후 days일 수요 예측
    future = model.make_future_dataframe(periods=days)
    forecast = model.predict(future)

    # 6. 예측 결과 정제 (product_id 컬럼 추가 및 numeric(12, 3) 포맷 적용)
    result = forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]].tail(days).copy()
    result["store_id"] = int(store_id)
    result["product_id"] = int(product_id)
    result["ds"] = pd.to_datetime(result["ds"]).dt.strftime("%Y-%m-%d")
    result["predicted_qty"] = result["yhat"].apply(to_numeric_qty)
    result["lower_qty"] = result["yhat_lower"].apply(to_numeric_qty)
    result["upper_qty"] = result["yhat_upper"].apply(to_numeric_qty)

    final_df = result[["store_id", "product_id", "ds", "predicted_qty", "lower_qty", "upper_qty"]]

    # 7. 출력 CSV 저장 시 BOM 제거 (순수 utf-8 사용)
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
    print("=== [OrderFit AI] 향후 7일 예상 판매량 ===")
    print(predictions.to_string(index=False))