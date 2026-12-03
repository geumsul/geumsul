"""카페 판매 데이터 EDA (#88).

1. 컬럼·기간·결측 확인
2. 매장 x 메뉴 x 날짜 일 판매량 집계
3. 요일 / 월 패턴 (서울시 커피-음료 요일 가중치와 비교)
4. 판매가 적은 메뉴, 판매 없는 날 비율

결과: reports/eda/summary.md + 그래프 png (그래프 글자는 한글 폰트 문제를 피하려고 영어 사용)

실행 (ai-module 폴더에서):
    python -m src.eda.run_eda
    python -m src.eda.run_eda --data-dir data/external/kaggle_coffee_sales --store-id 1
"""
import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # 창을 띄우지 않고 파일로만 저장
import matplotlib.pyplot as plt
import pandas as pd

from src.ingestion.cafe_sales import load_kaggle_coffee_sales, to_daily

# 서울시 상권분석서비스(추정매출-서울시) 커피-음료 요일 가중치 (#33, src/features/weekday_weights.py)
SEOUL_WEEKDAY_WEIGHTS = [1.01, 1.06, 1.07, 1.08, 1.11, 0.91, 0.76]
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def to_md(df: pd.DataFrame) -> str:
    """DataFrame → 마크다운 표 (추가 패키지 없이)."""
    header = "| " + " | ".join([str(df.index.name or "")] + [str(c) for c in df.columns]) + " |"
    sep = "|" + "---|" * (len(df.columns) + 1)
    rows = ["| " + " | ".join([str(i)] + [str(v) for v in row]) + " |" for i, row in zip(df.index, df.values)]
    return "\n".join([header, sep, *rows])


def describe_raw(tx: pd.DataFrame) -> pd.DataFrame:
    """매장별 기간, 거래 수, 메뉴 수."""
    return tx.groupby("store_id").agg(
        start=("sale_date", "min"),
        end=("sale_date", "max"),
        days=("sale_date", "nunique"),
        transactions=("quantity", "size"),
        menus=("menu_name", "nunique"),
    )


def menu_stats(daily: pd.DataFrame) -> pd.DataFrame:
    """메뉴별 하루 평균 판매량, 판매 0인 날 비율, 총 판매량."""
    stats = daily.groupby("menu_name")["quantity"].agg(
        mean_per_day="mean",
        zero_day_ratio=lambda q: (q == 0).mean(),
        total="sum",
    )
    return stats.sort_values("total", ascending=False)


def weekday_pattern(total: pd.Series) -> pd.Series:
    """요일별 하루 평균 판매량 / 전체 평균 (평균 1.0)."""
    by_day = total.groupby(total.index.day_of_week).mean()
    return by_day / by_day.mean()


def save_figures(total: pd.Series, weekday: pd.Series, monthly: pd.Series, stats: pd.DataFrame, out_dir: Path) -> None:
    # 1) 일 판매량 추이 + 7일 이동평균
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(total.index, total.values, color="#bbbbbb", linewidth=0.8, label="daily")
    ax.plot(total.index, total.rolling(7).mean(), color="#1f77b4", linewidth=2, label="7-day mean")
    ax.set_title("Daily total sales (cups)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "daily_total.png", dpi=120)
    plt.close(fig)

    # 2) 요일 패턴 vs 서울시 커피-음료 가중치
    fig, ax = plt.subplots(figsize=(7, 4))
    x = range(7)
    ax.bar([i - 0.2 for i in x], weekday.values, width=0.4, label="this data")
    ax.bar([i + 0.2 for i in x], SEOUL_WEEKDAY_WEIGHTS, width=0.4, label="Seoul coffee (public data)")
    ax.axhline(1.0, color="gray", linewidth=0.8, linestyle="--")
    ax.set_xticks(list(x), WEEKDAY_LABELS)
    ax.set_title("Weekday pattern (mean = 1.0)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "weekday_pattern.png", dpi=120)
    plt.close(fig)

    # 3) 월별 하루 평균
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar([str(p) for p in monthly.index], monthly.values)
    ax.set_title("Average daily sales by month")
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(out_dir / "monthly.png", dpi=120)
    plt.close(fig)

    # 4) 메뉴별 하루 평균 + 판매 0인 날 비율
    fig, ax1 = plt.subplots(figsize=(9, 4))
    ax1.bar(stats.index, stats["mean_per_day"], color="#1f77b4")
    ax1.set_ylabel("mean cups / day")
    ax1.tick_params(axis="x", rotation=45)
    ax2 = ax1.twinx()
    ax2.plot(stats.index, stats["zero_day_ratio"] * 100, color="#d62728", marker="o")
    ax2.set_ylabel("zero-sale days (%)", color="#d62728")
    ax1.set_title("Menu: mean daily sales vs zero-sale days")
    fig.tight_layout()
    fig.savefig(out_dir / "menu_sparsity.png", dpi=120)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="카페 판매 데이터 EDA")
    parser.add_argument("--data-dir", type=str, default="data/external/kaggle_coffee_sales", help="원본 데이터 폴더")
    parser.add_argument("--store-id", type=int, default=1, help="자세히 볼 매장 (기본: 1년치 본 데이터)")
    parser.add_argument("--out-dir", type=str, default="reports/eda", help="결과 저장 폴더")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. 원본 확인
    tx = load_kaggle_coffee_sales(args.data_dir)
    raw_summary = describe_raw(tx)

    # 2. 일 판매량 집계
    daily = to_daily(tx)
    store_daily = daily[daily["store_id"] == args.store_id]
    total = store_daily.groupby("sale_date")["quantity"].sum()

    # 3. 요일 / 월 패턴
    weekday = weekday_pattern(total)
    monthly = total.groupby(total.index.to_period("M")).mean()

    # 4. 메뉴별 판매량, 판매 0인 날
    stats = menu_stats(store_daily)
    no_sale_days = int((total == 0).sum())

    save_figures(total, weekday, monthly, stats, out_dir)

    weekday_table = pd.DataFrame(
        {"this data": weekday.values, "Seoul coffee": SEOUL_WEEKDAY_WEIGHTS}, index=WEEKDAY_LABELS
    ).T
    lines = [
        "# 카페 판매 데이터 EDA 요약",
        "",
        "## 1. 데이터 개요 (매장별)",
        to_md(raw_summary),
        "",
        f"## 2. 일 판매량 (store_id={args.store_id})",
        f"- 기간 {len(total)}일, 하루 평균 {total.mean():.1f}잔, 중앙값 {total.median():.0f}잔, 최대 {total.max()}잔",
        f"- 전체 판매가 0인 날: {no_sale_days}일",
        "",
        "## 3. 요일 패턴 (평균 1.0)",
        to_md(weekday_table.round(2)),
        "",
        "### 월별 하루 평균",
        to_md(monthly.round(1).rename("cups/day").to_frame()),
        "",
        "## 4. 메뉴별 판매량과 판매 0인 날 비율",
        to_md(stats.round(2)),
        "",
        "## 5. 그래프",
        "![daily total](daily_total.png)",
        "![weekday pattern](weekday_pattern.png)",
        "![monthly](monthly.png)",
        "![menu sparsity](menu_sparsity.png)",
    ]
    (out_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines))
    print(f"\n저장 위치: {out_dir.resolve()}")


if __name__ == "__main__":
    main()