from decimal import Decimal, ROUND_HALF_UP
import pandas as pd
from prophet import Prophet


def to_numeric_qty(val: float) -> Decimal:
    # 팀 DB 규칙: 수량은 numeric(12, 3) 기준에 맞춰 소수점 3자리 Decimal로 변환
    return Decimal(str(max(0.0, val))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def run_forecast(csv_path: str, store_id: str, item_id: str, days: int = 7) -> pd.DataFrame:
    # 1. 데이터 로드
    df = pd.read_csv(csv_path)

    # 2. 특정 매장 및 상품 필터링
    target_df = df[(df["store_id"] == store_id) & (df["item_id"] == item_id)].copy()
    if target_df.empty:
        raise ValueError(f"데이터가 없습니다: store_id={store_id}, item_id={item_id}")

    # 3. Prophet 입력 규격(ds: 날짜, y: 예측 대상 판매량)으로 변환
    prophet_df = target_df[["sale_date", "quantity"]].rename(
        columns={"sale_date": "ds", "quantity": "y"}
    )

    # 4. 모델 생성 및 학습 (주간 계절성 활성화)
    model = Prophet(weekly_seasonality=True, daily_seasonality=False)
    model.fit(prophet_df)

    # 5. 향후 days일 수요 예측
    future = model.make_future_dataframe(periods=days)
    forecast = model.predict(future)

    # 6. 예측 결과 정제 (음수 방지 및 numeric(12,3) 포맷 적용)
    result = forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]].tail(days).copy()
    result["predicted_qty"] = result["yhat"].apply(to_numeric_qty)
    result["lower_qty"] = result["yhat_lower"].apply(to_numeric_qty)
    result["upper_qty"] = result["yhat_upper"].apply(to_numeric_qty)

    return result[["ds", "predicted_qty", "lower_qty", "upper_qty"]]


if __name__ == "__main__":
    predictions = run_forecast(
        csv_path="data/raw/sample_sales.csv",
        store_id="ST001",
        item_id="ITEM001",
        days=7,
    )
    print("=== [OrderFit AI] 향후 7일 예상 판매량 ===")
    print(predictions.to_string(index=False))
