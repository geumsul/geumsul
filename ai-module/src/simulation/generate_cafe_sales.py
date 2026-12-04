"""카페 메뉴별 판매량 시뮬레이션 데이터 생성 (#33).

실제 데이터를 대체하는 용도가 아니라, 콜드스타트 전략과 메뉴 단위 예측을
검증하기 위한 실험용 데이터다.

판매량 = 기본 판매량 x 매장 규모 x 요일 가중치 x 기온 효과 x 비 효과 (+ 포아송 노이즈)

출력 (utf-8, BOM 없음)
- sales.csv   : store_id, menu_id, sale_date, quantity  (서버 sales 테이블 형식)
- menus.csv   : store_id, menu_id, name, category, price
- weather.csv : date, avg_temp, is_rain  (가상 날씨, 나중에 Prophet 외부 변수로 사용)

실행 (ai-module 폴더에서):
    python src/simulation/generate_cafe_sales.py
    python src/simulation/generate_cafe_sales.py --stores 50 --days 365
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

# 메뉴 정의
# temp: 기온 민감도 (+면 더울수록 많이 팔림, -면 추울수록 많이 팔림)
# rain: 비 오는 날 효과 (-0.10 = 10% 감소)
# weekend: 주말 추가 효과 (0.15 = 15% 증가)
MENUS = [
    {"menu_id": 1, "name": "아이스 아메리카노", "category": "커피", "price": 4500, "base": 40, "temp": 0.35, "rain": -0.10, "weekend": 0.00},
    {"menu_id": 2, "name": "핫 아메리카노", "category": "커피", "price": 4500, "base": 18, "temp": -0.35, "rain": 0.05, "weekend": 0.00},
    {"menu_id": 3, "name": "아이스 카페라떼", "category": "커피", "price": 5000, "base": 20, "temp": 0.25, "rain": -0.10, "weekend": 0.05},
    {"menu_id": 4, "name": "핫 카페라떼", "category": "커피", "price": 5000, "base": 12, "temp": -0.30, "rain": 0.05, "weekend": 0.05},
    {"menu_id": 5, "name": "바닐라라떼", "category": "커피", "price": 5500, "base": 10, "temp": 0.00, "rain": -0.05, "weekend": 0.10},
    {"menu_id": 6, "name": "콜드브루", "category": "커피", "price": 5500, "base": 8, "temp": 0.25, "rain": -0.10, "weekend": 0.20},
    {"menu_id": 7, "name": "자몽에이드", "category": "논커피", "price": 6000, "base": 6, "temp": 0.50, "rain": -0.15, "weekend": 0.20},
    {"menu_id": 8, "name": "유자차", "category": "논커피", "price": 5500, "base": 5, "temp": -0.50, "rain": 0.10, "weekend": 0.05},
    {"menu_id": 9, "name": "크로플", "category": "디저트", "price": 4500, "base": 7, "temp": 0.00, "rain": -0.05, "weekend": 0.30},
    {"menu_id": 10, "name": "치즈케이크", "category": "디저트", "price": 6500, "base": 5, "temp": 0.00, "rain": 0.00, "weekend": 0.15},
]

# 요일 가중치 (월~일, 평균 1.0)
# 출처: 서울시 상권분석서비스(추정매출-서울시) 커피-음료 매출 건수, 최근 4개 분기(2025년 3분기~2026년 2분기) 평균
# 계산: src/features/weekday_weights.py
WEEKDAY_WEIGHTS = [1.01, 1.06, 1.07, 1.08, 1.11, 0.91, 0.76]


def make_weather(dates: pd.DatetimeIndex, rng: np.random.Generator) -> pd.DataFrame:
    """서울 기온과 비슷한 패턴의 가상 날씨 (1월 약 -2도, 8월 약 27도)."""
    day_of_year = dates.day_of_year.to_numpy()
    seasonal = 12.5 + 14.5 * np.sin(2 * np.pi * (day_of_year - 115) / 365)
    avg_temp = seasonal + rng.normal(0, 2.5, len(dates))

    # 여름(6~8월)에 비 확률 높게
    month = dates.month.to_numpy()
    rain_prob = np.where(np.isin(month, [6, 7, 8]), 0.40, 0.18)
    is_rain = rng.random(len(dates)) < rain_prob

    return pd.DataFrame({"date": dates, "avg_temp": avg_temp.round(1), "is_rain": is_rain})


def generate(stores: int, start: str, days: int, seed: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start=start, periods=days, freq="D")
    weather = make_weather(dates, rng)

    temp = weather["avg_temp"].to_numpy()
    rain = weather["is_rain"].to_numpy()
    weekday = dates.day_of_week.to_numpy()  # 월=0 ~ 일=6
    weekday_w = np.array(WEEKDAY_WEIGHTS)[weekday]
    is_weekend = weekday >= 5

    sales_rows = []
    menu_rows = []
    for store_id in range(1, stores + 1):
        store_scale = rng.uniform(0.6, 1.4)  # 매장마다 규모가 다름
        for m in MENUS:
            menu_rows.append({
                "store_id": store_id, "menu_id": m["menu_id"], "name": m["name"],
                "category": m["category"], "price": m["price"],
            })
            temp_effect = np.exp(m["temp"] * (temp - 15) / 10)  # 15도 기준
            rain_effect = np.where(rain, 1 + m["rain"], 1.0)
            weekend_effect = np.where(is_weekend, 1 + m["weekend"], 1.0)

            expected = m["base"] * store_scale * weekday_w * temp_effect * rain_effect * weekend_effect
            quantity = rng.poisson(expected)  # 판매량은 0 이상의 정수

            sales_rows.append(pd.DataFrame({
                "store_id": store_id,
                "menu_id": m["menu_id"],
                "sale_date": dates.strftime("%Y-%m-%d"),
                "quantity": quantity,
            }))

    sales = pd.concat(sales_rows, ignore_index=True)
    menus = pd.DataFrame(menu_rows)
    weather["date"] = weather["date"].dt.strftime("%Y-%m-%d")
    return sales, menus, weather


def main() -> None:
    parser = argparse.ArgumentParser(description="카페 메뉴별 판매량 시뮬레이션 데이터 생성")
    parser.add_argument("--stores", type=int, default=1, help="가상 매장 수")
    parser.add_argument("--start", type=str, default="2026-05-01", help="시작 날짜")
    parser.add_argument("--days", type=int, default=210, help="생성할 일수")
    parser.add_argument("--seed", type=int, default=42, help="랜덤 시드 (같으면 같은 데이터)")
    parser.add_argument("--out-dir", type=str, default="data/simulated", help="저장 폴더")
    args = parser.parse_args()

    sales, menus, weather = generate(args.stores, args.start, args.days, args.seed)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sales.to_csv(out_dir / "sales.csv", index=False, encoding="utf-8")
    menus.to_csv(out_dir / "menus.csv", index=False, encoding="utf-8")
    weather.to_csv(out_dir / "weather.csv", index=False, encoding="utf-8")

    print(f"매장 {args.stores}개 x 메뉴 {len(MENUS)}개 x {args.days}일 = {len(sales)}행 생성")
    print(f"저장 위치: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
