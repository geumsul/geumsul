"""요일 가중치 계산 (#33).

출처: 서울 열린데이터광장 "서울시 상권분석서비스(추정매출-서울시)"
      서비스_업종_코드 CS100010 (커피-음료), 분기별 요일별 매출 건수

계산 방법
1. 분기마다 요일별 매출 건수를 그 분기에 있는 해당 요일 수로 나눠 "요일 하루 평균 건수"를 구한다.
   (분기마다 월요일이 13번일 수도, 14번일 수도 있어서 그대로 비교하면 왜곡됨)
2. 7개 요일 평균이 1.0이 되도록 정규화한다.
3. 최근 N개 분기(기본 4개 = 1년) 가중치를 평균한다.

금액이 아니라 건수를 쓰는 이유: 예측 대상이 판매 "잔 수"라서 결제 건수가 더 가깝다.

실행 (ai-module 폴더에서):
    python src/features/weekday_weights.py --csv data/external/seoul_sales_city.csv
"""
import argparse

import pandas as pd

COFFEE_CODE = "CS100010"  # 커피-음료
DAYS = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]


def weekday_counts(quarter_code: int) -> list[int]:
    """분기 코드(예: 20262 = 2026년 2분기)에 들어 있는 월~일 요일 수."""
    year, quarter = divmod(int(quarter_code), 10)
    start = pd.Timestamp(year=year, month=3 * (quarter - 1) + 1, day=1)
    end = start + pd.offsets.QuarterEnd(0)
    dates = pd.date_range(start, end, freq="D")
    return [int((dates.day_of_week == i).sum()) for i in range(7)]


def compute_weekday_weights(csv_path: str, recent_quarters: int = 4) -> pd.DataFrame:
    """분기별 요일 가중치 표 (행: 분기, 열: 월~일). 마지막 행 'recent_mean'이 최종 가중치."""
    # 공공데이터 CSV는 cp949 인코딩
    df = pd.read_csv(csv_path, encoding="cp949")
    coffee = df[df["서비스_업종_코드"] == COFFEE_CODE].sort_values("기준_년분기_코드")
    if coffee.empty:
        raise ValueError(f"커피-음료({COFFEE_CODE}) 데이터가 없습니다: {csv_path}")

    rows = {}
    for _, row in coffee.iterrows():
        counts = weekday_counts(row["기준_년분기_코드"])
        per_day = [row[f"{day}_매출_건수"] / n for day, n in zip(DAYS, counts)]
        mean = sum(per_day) / 7
        rows[int(row["기준_년분기_코드"])] = [v / mean for v in per_day]

    table = pd.DataFrame.from_dict(rows, orient="index", columns=DAYS)
    recent = table.tail(recent_quarters).mean()
    table.loc["recent_mean"] = recent / recent.mean()  # 평균 1.0 다시 맞춤
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description="커피-음료 업종 요일 가중치 계산")
    parser.add_argument("--csv", type=str, default="data/external/seoul_sales_city.csv", help="추정매출-서울시 CSV")
    parser.add_argument("--quarters", type=int, default=4, help="평균낼 최근 분기 수")
    args = parser.parse_args()

    table = compute_weekday_weights(args.csv, args.quarters)
    print("=== 분기별 요일 가중치 (커피-음료, 매출 건수 기준) ===")
    print(table.round(3).to_string())

    weights = [round(float(v), 2) for v in table.loc["recent_mean"]]
    print(f"\n최근 {args.quarters}개 분기 평균 → WEEKDAY_WEIGHTS = {weights}")


if __name__ == "__main__":
    main()
