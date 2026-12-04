"""아티제 소분류 형식의 가상 매장 판매 데이터 생성 (#89 데모용).

왜 필요한가
- 데모 매장 메뉴 = 아티제 소분류 6개 (에스프레소 음료, 브레드, 샌드위치, 양과자, 마카롱, 홀케이크)
- 아티제 실데이터는 아직 없고(샘플은 하루치 49줄), Maven/자판기 데이터는 분류가 달라 데모 메뉴와 맞지 않음
- 그래서 서버 데모 시드(server/scripts/seed_demo.py)와 같은 생성 규칙으로 "여러 가상 매장 x 1년치" 를 만들어
  글로벌 모델을 학습시키고, 데모 매장 메뉴 전부를 예측한다.
- 실제 데이터를 대체하는 게 아니라 파이프라인 시연·검증용 실험 데이터다. (모델 비교 근거는 Maven/자판기 결과)

생성 규칙 (seed_demo.py 와 동일)
    하루 판매량 = 평일 평균(daily) x 매장 규모 x 요일 배수 x 변동(±15%)
    요일 배수 기본값 = 서울시 상권분석 커피-음료 요일 가중치, 디저트·홀케이크는 주말↑ (가정)
    매장 규모만 매장마다 다르게 (0.6 ~ 1.4), store_id=1 은 데모 매장과 같은 규모(1.0)

실행 (ai-module 폴더에서):
    python src/simulation/artisee_like_sales.py
    python src/simulation/artisee_like_sales.py --stores 10 --days 365
"""
import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

KST = timezone(timedelta(hours=9))

# server/scripts/seed_demo.py 의 값과 맞춤 (#92). 바뀌면 같이 바꿀 것
WEEKDAY_FACTOR = (1.01, 1.06, 1.07, 1.08, 1.11, 0.91, 0.76)
WEEKEND_DESSERT = (0.9, 0.9, 0.95, 1.0, 1.15, 1.3, 1.1)
WEEKEND_CAKE = (0.6, 0.6, 0.7, 0.8, 1.3, 1.8, 1.5)
MENUS = [
    {"name": "에스프레소 음료", "daily": 110, "weekday": WEEKDAY_FACTOR},
    {"name": "브레드", "daily": 30, "weekday": WEEKDAY_FACTOR},
    {"name": "샌드위치", "daily": 18, "weekday": WEEKDAY_FACTOR},
    {"name": "양과자", "daily": 22, "weekday": WEEKEND_DESSERT},
    {"name": "마카롱", "daily": 16, "weekday": WEEKEND_DESSERT},
    {"name": "홀케이크", "daily": 3, "weekday": WEEKEND_CAKE},
]


def generate(stores: int, days: int, end: date, seed: int) -> pd.DataFrame:
    """가상 매장 x 소분류 x 날짜 일 판매량 (store_id, category, sale_date, quantity). end 날짜까지."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(end=pd.Timestamp(end), periods=days, freq="D")
    weekday = dates.day_of_week.to_numpy()

    frames = []
    for store_id in range(1, stores + 1):
        scale = 1.0 if store_id == 1 else rng.uniform(0.6, 1.4)
        for menu in MENUS:
            expected = menu["daily"] * scale * np.array(menu["weekday"])[weekday]
            quantity = np.round(expected * rng.uniform(0.85, 1.15, len(dates))).astype(int)
            frames.append(pd.DataFrame({
                "store_id": store_id,
                "category": menu["name"],
                "sale_date": dates,
                "quantity": quantity,
            }))
    return pd.concat(frames, ignore_index=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="아티제 소분류 형식 가상 매장 판매 데이터 생성")
    parser.add_argument("--stores", type=int, default=10, help="가상 매장 수 (1번 = 데모 매장 규모)")
    parser.add_argument("--days", type=int, default=365, help="생성 일수")
    parser.add_argument("--seed", type=int, default=92, help="랜덤 시드")
    parser.add_argument("--out", type=str, default="data/simulated/artisee_like_daily.csv")
    args = parser.parse_args()

    yesterday = datetime.now(KST).date() - timedelta(days=1)  # 오늘 판매는 아직 다 안 끝났으니 어제까지
    daily = generate(args.stores, args.days, yesterday, args.seed)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    daily.to_csv(out, index=False, encoding="utf-8")
    print(f"매장 {args.stores}개 x 소분류 {len(MENUS)}개 x {args.days}일 = {len(daily)}행 ({daily['sale_date'].min().date()} ~ {yesterday})")
    print(f"저장 위치: {out.resolve()}")


if __name__ == "__main__":
    main()
