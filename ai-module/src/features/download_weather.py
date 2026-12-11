"""Maven 기간 뉴욕 과거 날씨 받기 (#139 날씨 피처 실험용).

출처: Open-Meteo 과거 날씨 API (https://open-meteo.com/en/docs/historical-weather-api, 무료·키 없음)
좌표: 뉴욕 맨해튼 (40.7128, -74.0060). Maven 매장 3곳(Lower Manhattan, Hell's Kitchen, Astoria)이 모두 뉴욕이라 하나로 쓴다.
값: 하루 최고기온(°C) temp_max, 하루 강수량(mm) precip

결과: data/external/weather/maven_nyc.csv (date, temp_max, precip) — data/external 은 커밋하지 않는다

실행 (ai-module 폴더에서):
    python -m src.features.download_weather
"""
import argparse
from pathlib import Path

import pandas as pd
import requests

URL = "https://archive-api.open-meteo.com/v1/archive"


def download(lat: float, lon: float, start: str, end: str, tz: str) -> pd.DataFrame:
    res = requests.get(URL, params={
        "latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
        "daily": "temperature_2m_max,precipitation_sum", "timezone": tz,
    }, timeout=60)
    res.raise_for_status()
    daily = res.json()["daily"]
    return pd.DataFrame({
        "date": daily["time"],
        "temp_max": daily["temperature_2m_max"],
        "precip": daily["precipitation_sum"],
    })


def main() -> None:
    parser = argparse.ArgumentParser(description="Maven 기간 뉴욕 과거 날씨 받기 (Open-Meteo)")
    parser.add_argument("--start", default="2023-01-01")
    parser.add_argument("--end", default="2023-06-30")
    parser.add_argument("--out", default="data/external/weather/maven_nyc.csv")
    args = parser.parse_args()

    weather = download(40.7128, -74.0060, args.start, args.end, "America/New_York")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    weather.to_csv(out, index=False, encoding="utf-8")
    print(f"{len(weather)}일 ({weather['date'].iloc[0]} ~ {weather['date'].iloc[-1]}), "
          f"최고기온 {weather['temp_max'].min()} ~ {weather['temp_max'].max()}°C, "
          f"비 온 날 {(weather['precip'] > 0).sum()}일")
    print(f"저장 위치: {out.resolve()}")


if __name__ == "__main__":
    main()
