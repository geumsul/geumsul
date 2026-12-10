"""발주 시뮬레이션: 기준선·Prophet·LightGBM 예측으로 발주했을 때 재고 비교 (#140).

예측 오차(WAPE)만으로는 "사장님한테 뭐가 좋은지"가 안 보여서,
같은 검증 기간에 3가지 예측으로 매일 발주를 돌려 보고 품절과 남는 재고를 비교한다.
    naive_lag7          : 지난주 같은 요일 판매량 그대로
    prophet_per_series  : 매장 x 분류마다 Prophet
    lgbm_calendar       : 글로벌 LightGBM (서비스 모델)
세 방식 모두 같은 공식·같은 가정값을 쓰고, 예측값만 바꿔 넣는다.

시뮬레이션 단위
    매장 x 분류 = 품목 1개 (1개 팔 때 1개 사용, 단위 ea).
    Maven·자판기에는 레시피가 없어서 재료로 환산하지 않는다. 레시피 환산은 예측 합에 상수를 곱하는 것이라
    방식 간 비교 결과(어느 쪽이 품절·과잉이 적은지)는 그대로다.

추천 수량 공식 (server/app/services/draft_generation_service.py 의 calculate 와 같게)
    기간       = max(1, lead_time + order_cycle_days) 일, 오늘부터
    예측 수요  = 기간 안의 예측 판매량 합 → 소수 셋째 자리에서 올림
    부족분     = 예측 수요 + 안전재고 - 현재 재고 - 입고 예정 (입고 예정 = 아직 안 들어온 발주 전부, 도착일 상관없음)
    추천 수량  = 부족분이 0 보다 크면 묶음 단위(pack_size)로 올림
    발주는 하루 한 번

하루 순서
    1. 아침: 오늘 도착하는 발주를 재고에 더한다
    2. 발주: 위 공식으로 추천 수량만큼 발주 (도착 = 오늘 + lead_time)
    3. 판매: 실제 판매만큼 재고에서 뺀다. 재고보다 많이 팔리면 남는 만큼은 품절(못 판 수량, 다음 날로 넘기지 않음)

예측
    compare_models.py 와 같은 롤링 백테스트 학습 시점(cutoff)을 쓴다 (7일 x 4번).
    발주 기간이 2일(오늘·내일)이라 fold 마지막 날에는 다음 날 예측이 필요하다 → 각 fold 모델이 7 + lead_time 일을 예측한다.
    다음 fold 모델(그날 판매까지 학습한 모델)을 쓰지 않으므로 미래 데이터가 섞이지 않는다.

가정값 (데모 매장 server/scripts/seed_demo.py 완제품 품목 기준 비율, 매장 x 분류마다 첫 학습 마감일 전 28일 하루 평균으로 계산)
    lead_time = 1일, order_cycle_days = 1일
    안전재고  = 하루 평균 x 0.7   (데모: 브레드 20/30, 샌드위치 10/18, 양과자 20/22, 마카롱 15/16, 홀케이크 2/3 → 평균 약 0.7)
    묶음 단위 = 하루 평균 x 0.5 반올림, 최소 1   (데모 비율 0.3 ~ 0.9 의 중간)
    시작 재고 = 안전재고 + 하루 평균 x lead_time

결과: reports/order_simulation/<dataset>/
    summary.md   방식별 비교표 (품절 일수, 품절률, 못 판 비율, 평균 재고, 마지막 날 남은 재고)
    metrics.csv  위 표
    stock_by_day.png  방식별 일별 재고 추이 + 품절 품목 수
    simulation_log.csv  품목·날짜별 기록 (커밋하지 않음)

실행 (ai-module 폴더에서):
    python -m src.simulation.order_simulation                     # Maven
    python -m src.simulation.order_simulation --dataset vending   # 자판기
"""
import argparse
import logging
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

from src.ingestion.cafe_sales import to_daily
from src.models.compare_models import DATASETS, MIN_HISTORY_DAYS, predict_naive, predict_prophet
from src.models.evaluation import backtest_cutoffs, split_by_cutoff
from src.models.global_lgbm import fit_predict, make_features

logging.getLogger("cmdstanpy").disabled = True

QUANTITY_STEP = Decimal("0.001")
METHODS = [
    ("naive_lag7", "기준선 (지난주 같은 요일)"),
    ("prophet_per_series", "Prophet (매장별)"),
    ("lgbm_calendar", "LightGBM (통합, 서비스 모델)"),
]
COLORS = {"naive_lag7": "#257de0", "prophet_per_series": "#f47230", "lgbm_calendar": "#00b894"}


@dataclass(frozen=True)
class Assumptions:
    lead_time: int = 1
    order_cycle_days: int = 1
    safety_ratio: float = 0.7  # 안전재고 = 하루 평균 x 0.7
    pack_ratio: float = 0.5    # 묶음 단위 = 하루 평균 x 0.5

    @property
    def period_days(self) -> int:
        return max(1, self.lead_time + self.order_cycle_days)


# ---------------------------------------------------------------- 서버와 같은 계산

def to_server_qty(value: float) -> Decimal:
    """AI 가 서버에 적재하는 예측값과 같게: 음수 0, 소수 셋째 자리 반올림 (predict_demo.to_qty)."""
    return Decimal(str(max(0.0, float(value)))).quantize(QUANTITY_STEP, rounding=ROUND_HALF_UP)


def round_up_order_quantity(shortage: Decimal, pack_size: Decimal | None) -> Decimal:
    """draft_generation_service.round_up_order_quantity (단위 ea)."""
    if pack_size:
        return (shortage / pack_size).to_integral_value(rounding=ROUND_CEILING) * pack_size
    return shortage.to_integral_value(rounding=ROUND_CEILING)


def suggested_quantity(forecasts: list[Decimal], safety: Decimal, stock: Decimal, incoming: Decimal,
                       pack_size: Decimal) -> Decimal:
    """draft_generation_service.calculate 의 4번 (부족분 → 추천 수량). 부족분이 0 이하면 0."""
    forecast_qty = sum(forecasts, Decimal("0")).quantize(QUANTITY_STEP, rounding=ROUND_CEILING)
    shortage = forecast_qty + safety - stock - incoming
    if shortage <= 0:
        return Decimal("0")
    return round_up_order_quantity(shortage, pack_size)


# ---------------------------------------------------------------- 예측 (롤링 백테스트와 같은 cutoff)

def load_daily(dataset: str, level: str) -> pd.DataFrame:
    data_dir, loader = DATASETS[dataset]
    daily = to_daily(loader(data_dir), level=level)
    daily["sale_date"] = pd.to_datetime(daily["sale_date"])
    history = daily.groupby("store_id")["sale_date"].nunique()
    daily = daily[daily["store_id"].isin(history[history >= MIN_HISTORY_DAYS].index)].reset_index(drop=True)
    return daily.rename(columns={level: "item"})


def build_forecasts(daily: pd.DataFrame, n_folds: int, horizon: int, extra_days: int,
                    skip_prophet: bool) -> tuple[pd.DataFrame, list[pd.Timestamp]]:
    """fold 마다 (cutoff 까지 학습) → cutoff 다음날부터 horizon + extra_days 일 예측.

    반환: (model, fold, store_id, item, sale_date, pred) 행, cutoff 목록
    """
    level = "item"
    cutoffs = backtest_cutoffs(daily["sale_date"], n_folds, horizon)  # compare_models 와 같은 학습 시점
    features = make_features(daily, level)
    feat_dates = features["sale_date"]
    rows = []
    for fold, cutoff in enumerate(cutoffs, start=1):
        train, test = split_by_cutoff(daily, cutoff, horizon + extra_days)
        print(f"[fold {fold}] 학습 ~{cutoff.date()} / 예측 {test['sale_date'].min().date()} ~ {test['sale_date'].max().date()}")
        preds = {"naive_lag7": predict_naive(daily, test, level)}
        if not skip_prophet:
            preds["prophet_per_series"] = predict_prophet(train, test, level)

        train_mask = feat_dates <= cutoff
        test_mask = (feat_dates > cutoff) & (feat_dates <= cutoff + pd.Timedelta(days=horizon + extra_days))
        order = features.loc[test_mask, ["store_id", "item", "sale_date"]].astype({"store_id": int, "item": str})
        pred = pd.Series(fit_predict(features, train_mask, test_mask, "calendar"), index=pd.MultiIndex.from_frame(order))
        keys = pd.MultiIndex.from_frame(test[["store_id", "item", "sale_date"]].astype({"store_id": int, "item": str}))
        preds["lgbm_calendar"] = pred.reindex(keys).to_numpy()

        for model, values in preds.items():
            rows.append(pd.DataFrame({
                "model": model, "fold": fold, "store_id": test["store_id"].astype(int).to_numpy(),
                "item": test["item"].astype(str).to_numpy(), "sale_date": test["sale_date"].to_numpy(), "pred": values,
            }))
    return pd.concat(rows, ignore_index=True), cutoffs


# ---------------------------------------------------------------- 시뮬레이션

def series_params(daily: pd.DataFrame, first_cutoff: pd.Timestamp, a: Assumptions) -> pd.DataFrame:
    """매장 x 분류별 가정값 (첫 학습 마감일 전 28일 하루 평균 기준 → 검증 기간 정보를 쓰지 않음)."""
    recent_start = first_cutoff - pd.Timedelta(days=27)  # 사장님이 최근 4주 판매를 보고 정한다고 가정
    train = daily[(daily["sale_date"] >= recent_start) & (daily["sale_date"] <= first_cutoff)]
    avg = train.groupby(["store_id", "item"])["quantity"].mean().rename("daily_avg").reset_index()
    avg["item"] = avg["item"].astype(str)
    avg["safety"] = (avg["daily_avg"] * a.safety_ratio).round().astype(int)
    avg["pack_size"] = (avg["daily_avg"] * a.pack_ratio).round().clip(lower=1).astype(int)
    avg["start_stock"] = (avg["safety"] + avg["daily_avg"] * a.lead_time).round().astype(int)
    return avg


def simulate_series(days: list[pd.Timestamp], demand: dict, forecast_for, params, a: Assumptions) -> list[dict]:
    """품목 하나를 매일 돌린다. forecast_for(오늘, 대상 날짜) → 예측값(float) 또는 None."""
    safety = Decimal(int(params.safety))
    pack = Decimal(int(params.pack_size))
    stock = Decimal(int(params.start_stock))
    pipeline: dict[pd.Timestamp, Decimal] = {}  # 도착일 → 수량 (ORDERED 발주)
    log = []
    for today in days:
        received = pipeline.pop(today, Decimal("0"))
        stock += received
        incoming = sum(pipeline.values(), Decimal("0"))

        targets = [today + pd.Timedelta(days=k) for k in range(a.period_days)]
        forecasts = [to_server_qty(v) for v in (forecast_for(today, d) for d in targets) if v is not None]
        order = suggested_quantity(forecasts, safety, stock, incoming, pack)
        if order > 0:
            arrival = today + pd.Timedelta(days=a.lead_time)
            pipeline[arrival] = pipeline.get(arrival, Decimal("0")) + order

        want = Decimal(int(demand.get(today, 0)))
        sold = min(stock, want)
        lost = want - sold
        stock -= sold
        log.append({
            "sale_date": today, "received": float(received), "ordered": float(order), "demand": float(want),
            "sold": float(sold), "lost": float(lost), "end_stock": float(stock),
        })
    return log


def run_simulation(daily: pd.DataFrame, forecasts: pd.DataFrame, cutoffs: list[pd.Timestamp], horizon: int,
                   a: Assumptions) -> pd.DataFrame:
    """방식 x 품목 x 날짜 기록."""
    params = series_params(daily, cutoffs[0], a)
    sim_days = sorted(daily.loc[daily["sale_date"] > cutoffs[0], "sale_date"].unique())
    sim_days = [pd.Timestamp(d) for d in sim_days]

    def fold_of(day: pd.Timestamp) -> int:
        """그날 발주할 때 쓸 수 있는 가장 최근 모델 = cutoff < 오늘 인 마지막 fold."""
        return max(i for i, c in enumerate(cutoffs, start=1) if c < day)

    actual = daily.assign(item=daily["item"].astype(str)).set_index(["store_id", "item", "sale_date"])["quantity"].sort_index()
    fc = forecasts.set_index(["model", "fold", "store_id", "item", "sale_date"])["pred"].sort_index()

    logs = []
    for model in forecasts["model"].unique():
        for p in params.itertuples(index=False):
            demand = actual.loc[(p.store_id, p.item)].to_dict()

            def forecast_for(today, target, model=model, p=p):
                v = fc.get((model, fold_of(today), p.store_id, p.item, target))
                return None if v is None or pd.isna(v) else float(v)

            for row in simulate_series(sim_days, demand, forecast_for, p, a):
                logs.append({"model": model, "store_id": p.store_id, "item": p.item, **row})
    return pd.DataFrame(logs)


# ---------------------------------------------------------------- 결과

def summarize(log: pd.DataFrame) -> pd.DataFrame:
    rows = []
    last_day = log["sale_date"].max()
    n_days = log["sale_date"].nunique()
    for model, label in METHODS:
        part = log[log["model"] == model]
        if part.empty:
            continue
        daily_total = part.groupby("sale_date")[["end_stock", "demand"]].sum()
        rows.append({
            "방식": label,
            "품절 일수 (품목x일)": int((part["lost"] > 0).sum()),
            "품절률": (part["lost"] > 0).mean(),
            "못 판 비율 (수량)": part["lost"].sum() / part["demand"].sum(),
            "평균 재고 (하루 끝, 전체 합)": daily_total["end_stock"].mean(),
            "평균 재고 일수": daily_total["end_stock"].mean() / daily_total["demand"].mean(),
            "마지막 날 남은 재고": part.loc[part["sale_date"] == last_day, "end_stock"].sum(),
            "총 발주량": part["ordered"].sum(),
            "_days": n_days,
        })
    return pd.DataFrame(rows)


def to_md(table: pd.DataFrame) -> str:
    cols = [c for c in table.columns if not c.startswith("_")]
    fmt = {
        "품절률": "{:.1%}", "못 판 비율 (수량)": "{:.2%}", "평균 재고 (하루 끝, 전체 합)": "{:,.1f}",
        "평균 재고 일수": "{:.2f}", "마지막 날 남은 재고": "{:,.0f}", "총 발주량": "{:,.0f}",
    }
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in table.iterrows():
        lines.append("| " + " | ".join(fmt.get(c, "{}").format(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def set_korean_font() -> None:
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in ["Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR"]:
        if name in installed:
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False


def draw_chart(log: pd.DataFrame, dataset_label: str, out: Path) -> None:
    """위: 하루 끝 재고(전체 합) / 아래: 그날 품절 난 품목 수."""
    set_korean_font()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6.5), dpi=150, sharex=True,
                                   gridspec_kw={"height_ratios": [2.2, 1]})
    for model, label in METHODS:
        part = log[log["model"] == model]
        if part.empty:
            continue
        by_day = part.groupby("sale_date").agg(end_stock=("end_stock", "sum"), stockouts=("lost", lambda s: (s > 0).sum()))
        ax1.plot(by_day.index, by_day["end_stock"], color=COLORS[model], linewidth=2, label=label)
        ax2.plot(by_day.index, by_day["stockouts"], color=COLORS[model], linewidth=2, marker="o", markersize=4, label=label)
    demand = log[log["model"] == log["model"].iloc[0]].groupby("sale_date")["demand"].sum()
    ax1.plot(demand.index, demand, color="#9c9c9c", linewidth=1.2, linestyle="--", label="실제 판매량 (참고)")

    ax1.set_title(f"발주 시뮬레이션: 방식별 재고 추이 — {dataset_label}", fontsize=13, loc="left", pad=34)
    ax1.set_ylabel("하루 끝 재고 (전체 품목 합)", fontsize=10, color="#555555")
    ax2.set_ylabel("품절 난 품목 수", fontsize=10, color="#555555")
    ax1.set_ylim(bottom=0)
    ax2.set_ylim(bottom=0)
    ax2.yaxis.get_major_locator().set_params(integer=True)
    for ax in (ax1, ax2):
        ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
        for side in ["top", "right", "left"]:
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#999999")
        ax.tick_params(axis="y", colors="#777777", length=0)
    ax1.legend(frameon=False, fontsize=9, ncol=4, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax2.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%m/%d"))
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


DATASET_LABELS = {
    "maven": "Maven 카페 (가상, 3개 매장)",
    "vending": "커피 자판기 (실거래, 1곳)",
    "french_bakery": "프랑스 베이커리 (실거래, 1곳)",
}


def write_summary(table: pd.DataFrame, log: pd.DataFrame, dataset: str, a: Assumptions, out_dir: Path) -> str:
    start, end = log["sale_date"].min().date(), log["sale_date"].max().date()
    n_series = log[["store_id", "item"]].drop_duplicates().shape[0]
    lines = [
        f"# 발주 시뮬레이션 결과 (#140) — {DATASET_LABELS.get(dataset, dataset)}",
        "",
        f"- 기간: {start} ~ {end} ({table['_days'].iloc[0]}일, 롤링 백테스트 7일 x 4번과 같은 검증 기간)",
        f"- 품목: 매장 x 분류 {n_series}개 (1개 팔 때 1개 사용, ea)",
        "- 공식: server/app/services/draft_generation_service.py 와 같음 "
        "(예측 수요 + 안전재고 - 현재 재고 - 입고 예정 → 묶음 단위 올림, 하루 한 번 발주)",
        f"- 가정값: 리드타임 {a.lead_time}일, 발주 주기 {a.order_cycle_days}일 (예측 기간 {a.period_days}일), "
        f"안전재고 = 하루 평균 x {a.safety_ratio}, 묶음 단위 = 하루 평균 x {a.pack_ratio} (최소 1), "
        f"시작 재고 = 안전재고 + 하루 평균 x 리드타임 (하루 평균은 첫 학습 마감일 전 28일 기준)",
        "- 품절: 재고보다 많이 팔리면 남는 만큼은 못 판 것 (다음 날로 넘기지 않음)",
        "",
        to_md(table),
        "",
        "- 품절 일수: 품절이 난 (품목, 날짜) 수 / 품절률: 그 비율",
        "- 못 판 비율: 품절로 못 판 수량 / 실제 판매 수요",
        "- 평균 재고 일수: 평균 재고가 하루 판매량의 몇 배인지 (높을수록 재고를 많이 들고 있음)",
        "",
        "그래프: stock_by_day.png",
    ]
    text = "\n".join(lines)
    (out_dir / "summary.md").write_text(text + "\n", encoding="utf-8")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="발주 시뮬레이션 (기준선·Prophet·LightGBM 재고 비교)")
    parser.add_argument("--dataset", choices=list(DATASETS), default="maven")
    parser.add_argument("--folds", type=int, default=4)
    parser.add_argument("--horizon", type=int, default=7)
    parser.add_argument("--skip-prophet", action="store_true", help="Prophet 생략 (빠른 확인용)")
    parser.add_argument("--out-dir", type=str, default="reports/order_simulation")
    args = parser.parse_args()

    a = Assumptions()
    out_dir = Path(args.out_dir) / args.dataset
    out_dir.mkdir(parents=True, exist_ok=True)

    daily = load_daily(args.dataset, "category")
    forecasts, cutoffs = build_forecasts(daily, args.folds, args.horizon, a.period_days - 1, args.skip_prophet)
    log = run_simulation(daily, forecasts, cutoffs, args.horizon, a)
    log.to_csv(out_dir / "simulation_log.csv", index=False, encoding="utf-8")

    table = summarize(log)
    table.drop(columns=["_days"]).to_csv(out_dir / "metrics.csv", index=False, encoding="utf-8")
    draw_chart(log, DATASET_LABELS.get(args.dataset, args.dataset), out_dir / "stock_by_day.png")
    print()
    print(write_summary(table, log, args.dataset, a, out_dir))
    print(f"\n저장 위치: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
