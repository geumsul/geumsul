"""카페 판매 데이터 → 표준 형식 변환 (#88, #89).

데이터 출처마다 컬럼이 달라서, 먼저 아래 "표준 형식"으로 바꾼 뒤 EDA·학습에 사용한다.
아티제 데이터가 오면 load_artisee() 같은 함수만 추가하면 나머지 코드는 그대로 쓴다.

표준 거래 형식 (load_* 함수의 출력)
    store_id(int), category(str), menu_name(str), sold_at(datetime), sale_date(date), quantity(int), amount(float)
    category: 메뉴 분류 (예: Coffee, Tea, Bakery). 예측 단위를 분류로 맞추기 위해 사용 (#89)

표준 일별 형식 (to_daily 의 출력)
    store_id, <level>, sale_date, quantity   ← level 은 "menu_name" 또는 "category", 판매 없는 날은 0
"""
from pathlib import Path

import pandas as pd

STANDARD_COLUMNS = ["store_id", "category", "menu_name", "sold_at", "sale_date", "quantity", "amount"]


def _vending_category(menu_name: str) -> str:
    """자판기 메뉴명 → Maven 데이터와 같은 분류 이름."""
    name = menu_name.lower()
    if "chocolate" in name or "cocoa" in name:
        return "Drinking Chocolate"
    if "tea" in name:
        return "Tea"
    return "Coffee"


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
        menu_name = raw["coffee_name"].str.strip()
        frames.append(pd.DataFrame({
            "store_id": store_id,
            "category": menu_name.map(_vending_category),
            "menu_name": menu_name,
            "sold_at": pd.to_datetime(raw["datetime"], format="mixed"),
            "sale_date": pd.to_datetime(raw["date"]).dt.date,
            "quantity": 1,
            "amount": raw["money"].astype(float),
        }))
    if not frames:
        raise FileNotFoundError(f"index_1.csv / index_2.csv 가 없습니다: {data_dir}")
    return pd.concat(frames, ignore_index=True)[STANDARD_COLUMNS]


def load_maven_coffee_shop(data_dir: str) -> pd.DataFrame:
    """Kaggle "Coffee Shop Sales" (Maven Roasters, 가상 매장 3곳, 2023-01 ~ 2023-06).

    파일: coffee_shop_sales.xlsx (시트 Transactions). 읽으려면 openpyxl 필요.
    store_id 는 원본 값(3, 5, 8) 그대로, category 는 product_category, menu_name 은 product_detail.
    """
    path = Path(data_dir) / "coffee_shop_sales.xlsx"
    if not path.exists():
        raise FileNotFoundError(f"coffee_shop_sales.xlsx 가 없습니다: {data_dir}")
    raw = pd.read_excel(path, sheet_name="Transactions")
    sold_at = pd.to_datetime(raw["transaction_date"].astype(str) + " " + raw["transaction_time"].astype(str))
    return pd.DataFrame({
        "store_id": raw["store_id"].astype(int),
        "category": raw["product_category"].str.strip(),
        "menu_name": raw["product_detail"].str.strip(),
        "sold_at": sold_at,
        "sale_date": sold_at.dt.date,
        "quantity": raw["transaction_qty"].astype(int),
        "amount": (raw["transaction_qty"] * raw["unit_price"]).astype(float),
    })[STANDARD_COLUMNS]


REGULAR_DAY_SHARE = 0.8   # 프랑스 베이커리: 영업일의 80% 이상 팔린 상품만 (정규 상품)
MIN_UNIT_PRICE = 0.5      # 0.5€ 미만은 상품이 아닌 부가 항목으로 보고 제외 (예: COUPE 0.15€)


def load_french_bakery(data_dir: str) -> pd.DataFrame:
    """Kaggle "French Bakery Daily Sales" (matthieugimbert/french-bakery-daily-sales, 실제 매장 1곳, 2021-01 ~ 2022-09).

    파일: Bakery sales.csv (한 행 = 영수증의 상품 한 줄). 라이선스: Data files © Original Authors → 데이터는 커밋하지 않는다.
    - 상품이 149개라 하루 1~2개 팔리는 상품이 많다 → 영업일의 80% 이상 팔린 "정규 상품"만 쓴다
    - 0.5€ 미만 항목(COUPE 0.15€ 등)은 상품이 아닌 부가 항목으로 보고 제외
    - 반품(음수 수량)은 그대로 더해서 판매량에서 빠지게 한다 (아티제 정리 규칙과 같음)
    - 분류가 따로 없어서 category = menu_name = 상품 이름 (예측 단위 = 상품)
    """
    path = Path(data_dir) / "Bakery sales.csv"
    if not path.exists():
        raise FileNotFoundError(f"Bakery sales.csv 가 없습니다: {data_dir}")
    raw = pd.read_csv(path, encoding="utf-8-sig")
    raw["article"] = raw["article"].str.strip()
    raw["price"] = raw["unit_price"].str.replace("€", "").str.replace(",", ".").str.strip().astype(float)

    open_days = raw["date"].nunique()
    stats = raw.groupby("article").agg(days=("date", "nunique"), price=("price", "median"))
    regular = stats[(stats["days"] / open_days >= REGULAR_DAY_SHARE) & (stats["price"] >= MIN_UNIT_PRICE)].index
    raw = raw[raw["article"].isin(regular)]

    sold_at = pd.to_datetime(raw["date"] + " " + raw["time"])
    return pd.DataFrame({
        "store_id": 1,
        "category": raw["article"],
        "menu_name": raw["article"],
        "sold_at": sold_at,
        "sale_date": sold_at.dt.date,
        "quantity": raw["Quantity"].round().astype(int),
        "amount": (raw["Quantity"] * raw["price"]).astype(float),
    })[STANDARD_COLUMNS]


def to_daily(transactions: pd.DataFrame, level: str = "menu_name") -> pd.DataFrame:
    """거래 데이터 → 매장 x level(메뉴 또는 분류) x 날짜 일 판매량. 매장 영업 기간 안에서 판매 없는 날은 0."""
    keys = ["store_id", level, "sale_date"]
    df = transactions.copy()
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    daily = df.groupby(keys, as_index=False)["quantity"].sum()

    filled = []
    for store_id, store_df in daily.groupby("store_id"):
        dates = pd.date_range(store_df["sale_date"].min(), store_df["sale_date"].max(), freq="D")
        items = store_df[level].unique()
        grid = pd.MultiIndex.from_product([[store_id], items, dates], names=keys)
        filled.append(store_df.set_index(keys).reindex(grid, fill_value=0).reset_index())
    return pd.concat(filled, ignore_index=True)
