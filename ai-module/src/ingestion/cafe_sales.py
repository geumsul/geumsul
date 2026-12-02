"""카페 판매 데이터 → 표준 형식 변환 (#88).

데이터 출처마다 컬럼이 달라서, 먼저 아래 "표준 형식"으로 바꾼 뒤 EDA·학습에 사용한다.
아티제 데이터가 오면 load_artisee() 같은 함수만 추가하면 나머지 코드는 그대로 쓴다.

표준 거래 형식 (load_* 함수의 출력)
    store_id(int), menu_name(str), sold_at(datetime), sale_date(date), quantity(int), amount(float)

표준 일별 형식 (to_daily 의 출력)
    store_id, menu_name, sale_date, quantity   ← 판매 없는 날은 0으로 채움
"""
from pathlib import Path

import pandas as pd

STANDARD_COLUMNS = ["store_id", "menu_name", "sold_at", "sale_date", "quantity", "amount"]


def load_kaggle_coffee_sales(data_dir: str) -> pd.DataFrame:
    """Kaggle "Coffee Sales" (ihelon/coffee-sales) 자판기 거래 데이터.

    index_1.csv → store_id=1 (본 데이터, 약 1년)
    index_2.csv → store_id=2 (다른 자판기로 보임, 약 41일)
    한 행 = 한 잔 판매이므로 quantity=1.
    """
    frames = []
    for store_id, file_name in [(1, "index_1.csv"), (2, "index_2.csv")]:
        path = Path(data_dir) / file_name
        if not path.exists():
            continue
        raw = pd.read_csv(path, encoding="utf-8-sig")
        frames.append(pd.DataFrame({
            "store_id": store_id,
            "menu_name": raw["coffee_name"].str.strip(),
            "sold_at": pd.to_datetime(raw["datetime"], format="mixed"),
            "sale_date": pd.to_datetime(raw["date"]).dt.date,
            "quantity": 1,
            "amount": raw["money"].astype(float),
        }))
    if not frames:
        raise FileNotFoundError(f"index_1.csv / index_2.csv 가 없습니다: {data_dir}")
    return pd.concat(frames, ignore_index=True)[STANDARD_COLUMNS]


def to_daily(transactions: pd.DataFrame) -> pd.DataFrame:
    """거래 데이터 → 매장 x 메뉴 x 날짜 일 판매량. 매장 영업 기간 안에서 판매 없는 날은 0."""
    df = transactions.copy()
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    daily = df.groupby(["store_id", "menu_name", "sale_date"], as_index=False)["quantity"].sum()

    filled = []
    for store_id, store_df in daily.groupby("store_id"):
        dates = pd.date_range(store_df["sale_date"].min(), store_df["sale_date"].max(), freq="D")
        menus = store_df["menu_name"].unique()
        grid = pd.MultiIndex.from_product([[store_id], menus, dates], names=["store_id", "menu_name", "sale_date"])
        filled.append(
            store_df.set_index(["store_id", "menu_name", "sale_date"]).reindex(grid, fill_value=0).reset_index()
        )
    return pd.concat(filled, ignore_index=True)