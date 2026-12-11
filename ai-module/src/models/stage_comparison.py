"""단계별 예측 개선 비교표·그래프 (#138).

최종 발표용으로 "지난주 같은 요일(기준선) → Prophet → LightGBM" 순서로 예측이 얼마나 좋아졌는지 정리한다.
새로 실험하지 않고, compare_models.py 가 만든 결과(reports/model_comparison/{maven,vending}/metrics.csv)를 읽는다.

결과 (reports/model_comparison/):
    stage_comparison.md   비교표 (WAPE, MAE, 기준선 대비 개선율)
    stage_comparison.png  막대 그래프 (WAPE, 막대 3개 x 데이터셋 2개)

실행 (ai-module 폴더에서):
    python -m src.models.compare_models                   # maven 결과 (이미 있으면 생략)
    python -m src.models.compare_models --dataset vending # 자판기 결과 (이미 있으면 생략)
    python -m src.models.stage_comparison
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager

REPORT_DIR = Path("reports/model_comparison")

# 비교할 3단계 (compare_models 의 model 이름 → 발표용 이름)
STAGES = [
    ("naive_lag7", "기준선 (지난주 같은 요일)"),
    ("prophet_per_series", "Prophet (매장별)"),
    ("lgbm_calendar", "LightGBM (통합, 서비스 모델)"),
]
DATASETS = [
    ("maven", "Maven 카페 (가상, 3개 매장)"),
    ("vending", "커피 자판기 (실거래, 1곳)"),
]
COLORS = ["#257de0", "#f47230", "#00b894"]  # 범주형 1~3번 (고정 순서)


def set_korean_font() -> None:
    """한글이 깨지지 않게 설치된 한글 글꼴을 고른다 (Windows: 맑은 고딕)."""
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in ["Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR"]:
        if name in installed:
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False


def load_metrics(dataset: str) -> pd.DataFrame:
    path = REPORT_DIR / dataset / "metrics.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} 가 없습니다. 먼저 python -m src.models.compare_models --dataset {dataset} 를 실행하세요.")
    return pd.read_csv(path, encoding="utf-8").set_index("model")


def build_table() -> pd.DataFrame:
    rows = []
    for dataset, dataset_label in DATASETS:
        metrics = load_metrics(dataset)
        base_wape = metrics.loc[STAGES[0][0], "wape"]
        for model, label in STAGES:
            wape = metrics.loc[model, "wape"]
            rows.append({
                "dataset": dataset_label,
                "stage": label,
                "wape": wape,
                "mae": metrics.loc[model, "mae"],
                "improve_vs_base": (base_wape - wape) / base_wape,
            })
    return pd.DataFrame(rows)


def pct(x: float) -> str:
    return f"{x * 100:+.1f}%" if abs(x) > 1e-9 else "-"


def write_markdown(table: pd.DataFrame, out: Path) -> None:
    lines = [
        "# 단계별 예측 개선 비교 (#138)",
        "",
        "- 롤링 백테스트: 7일 예측 x 4번, 매번 그 시점까지 데이터로 재학습 (compare_models.py)",
        "- 예측 단위: 매장 x 메뉴 분류 x 일",
        "- WAPE = sum|실제-예측| / sum(실제), 낮을수록 좋음. 개선율 = (기준선 WAPE - 모델 WAPE) / 기준선 WAPE",
        "",
    ]
    for dataset_label, part in table.groupby("dataset", sort=False):
        lines += [f"## {dataset_label}", "", "| 단계 | WAPE | MAE | 기준선 대비 개선율 |", "|---|---|---|---|"]
        for row in part.itertuples(index=False):
            lines.append(f"| {row.stage} | {row.wape:.3f} | {row.mae:.3f} | {pct(row.improve_vs_base)} |")
        lgbm = part.iloc[2].wape
        prophet = part.iloc[1].wape
        lines += ["", f"- LightGBM 은 Prophet 대비 WAPE {(prophet - lgbm) / prophet * 100:.1f}% 감소", ""]
    lines += [
        "## 자판기 데이터에서 Prophet 이 기준선보다 나쁜 이유",
        "",
        "- 자판기는 하루 판매량이 적고(하루 평균 약 9잔) 월별 변동이 커서, 분류마다 따로 학습한 Prophet 이 "
        "짧은 기간의 오르내림을 추세로 따라가 검증 기간에 빗나간 것으로 본다. 판매량이 가장 많은 Coffee 에서 "
        "차이가 컸다(분류별 WAPE: 기준선 0.210, Prophet 0.342).",
        "- 반대로 \"지난주 같은 요일 판매량\"은 최근 수준을 그대로 쓰기 때문에, 변동이 큰 작은 데이터에서는 "
        "단순하지만 강한 기준선이 된다. LightGBM 은 이 기준선보다도 좋았다(0.290 → 0.274).",
        "",
    ]
    out.write_text("\n".join(lines), encoding="utf-8")


def draw_chart(table: pd.DataFrame, out: Path) -> None:
    set_korean_font()
    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    n = len(STAGES)
    width = 0.24
    gap = 0.02
    groups = [label for _, label in DATASETS]
    for i, (_, stage_label) in enumerate(STAGES):
        values = [table[(table.dataset == g) & (table.stage == stage_label)].wape.iloc[0] for g in groups]
        xs = [k + (i - (n - 1) / 2) * (width + gap) for k in range(len(groups))]
        bars = ax.bar(xs, values, width=width, color=COLORS[i], label=stage_label, zorder=3)
        for bar, v in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.006, f"{v:.3f}",
                    ha="center", va="bottom", fontsize=10, color="#333333")

    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups, fontsize=11)
    ax.set_ylabel("WAPE (낮을수록 좋음)", fontsize=10, color="#555555")
    ax.set_ylim(0, max(table.wape) * 1.2)
    ax.set_title("단계별 예측 오차 비교 (롤링 백테스트 7일 x 4회)", fontsize=13, loc="left", pad=12)
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8, zorder=0)
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#999999")
    ax.tick_params(axis="y", colors="#777777", length=0)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=10, loc="upper left", ncol=3, bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def main() -> None:
    table = build_table()
    md_path = REPORT_DIR / "stage_comparison.md"
    png_path = REPORT_DIR / "stage_comparison.png"
    write_markdown(table, md_path)
    draw_chart(table, png_path)
    print(md_path.read_text(encoding="utf-8"))
    print(f"그래프 저장: {png_path.resolve()}")


if __name__ == "__main__":
    main()
