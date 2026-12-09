"""외부 피처: 공휴일 여부, 날씨 (#139 피처 추가 실험).

데이터셋마다 지역이 달라서, 지역을 아는 데이터셋에만 붙인다.
    maven   : 미국 뉴욕 매장 3곳 (Lower Manhattan, Hell's Kitchen, Astoria) → 미국 연방 공휴일, 뉴욕 날씨
    vending : Kaggle 페이지에 위치가 적혀 있지 않음 → 공휴일·날씨를 붙일 수 없어서 붙이지 않는다

공휴일
    출처: 미국 인사관리처(OPM) 연방 공휴일 표 (https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/)
    Maven 기간(2023-01-01 ~ 2023-06-30)의 연방 공휴일. 1/1 이 일요일이라 대체 공휴일 1/2(월)을 쓴다.
    예측 시점에 미리 알 수 있는 값이라 서비스에도 쓸 수 있다 (서비스는 한국 공휴일로 바꿔야 함).

날씨
    출처: Open-Meteo 과거 날씨 API (https://open-meteo.com/en/docs/historical-weather-api), 뉴욕 맨해튼 좌표
    받기: python -m src.features.download_weather → data/external/weather/maven_nyc.csv (커밋하지 않음)
    주의: 실험에는 "실제로 관측된" 날씨를 쓴다. 실제 서비스에서는 미래 날씨를 예보로만 알 수 있으므로
          이 실험 결과는 "예보가 완벽할 때"의 최대 효과다. 서버가 날씨를 받지 않아 서비스에는 반영하지 않는다 (#54, #126).
"""
from pathlib import Path

import pandas as pd

US_FEDERAL_HOLIDAYS_2023_H1 = {
    "2023-01-02": "New Year's Day (대체 공휴일)",
    "2023-01-16": "Martin Luther King Jr. Day",
    "2023-02-20": "Presidents' Day",
    "2023-05-29": "Memorial Day",
    "2023-06-19": "Juneteenth",
}

HOLIDAYS = {"maven": US_FEDERAL_HOLIDAYS_2023_H1}
WEATHER_FILES = {"maven": "data/external/weather/maven_nyc.csv"}


def add_external_features(daily: pd.DataFrame, dataset: str) -> pd.DataFrame:
    """일별 데이터에 is_holiday, temp_max, precip 를 붙인다. 지역을 모르는 데이터셋은 그대로 돌려준다."""
    df = daily.copy()
    dates = pd.to_datetime(df["sale_date"])

    holidays = HOLIDAYS.get(dataset)
    if holidays is not None:
        df["is_holiday"] = dates.dt.strftime("%Y-%m-%d").isin(holidays).astype(int)

    weather_file = WEATHER_FILES.get(dataset)
    if weather_file is not None:
        path = Path(weather_file)
        if path.exists():
            weather = pd.read_csv(path, encoding="utf-8", parse_dates=["date"])
            weather = weather.set_index("date")[["temp_max", "precip"]]
            df["temp_max"] = dates.map(weather["temp_max"]).to_numpy()
            df["precip"] = dates.map(weather["precip"]).to_numpy()
        else:
            print(f"경고: {weather_file} 가 없어 날씨 피처를 건너뜁니다. "
                  "python -m src.features.download_weather 를 먼저 실행하세요.")
    return df
