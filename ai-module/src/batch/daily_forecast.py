"""매일 예측 배치 (#149): 서버 실제 판매 → 글로벌 LightGBM 학습 → 오늘부터 7일 예측 → 적재 바디(JSON) 저장.

적재·초안 생성은 서버 쪽 server/scripts/run_forecast_pipeline.py 가 이 JSON 을 읽어서 한다.
    scripts/run_daily_forecast.sh
      1) docker compose --profile batch run --rm ai-batch python -m src.batch.daily_forecast
      2) python -m scripts.run_forecast_pipeline --file <이 JSON> --print-summary-json

흐름
1. 사장님 계정으로 로그인 → GET /stores/me (매장 id), GET /menus/ (판매 중인 메뉴 이름 → id)
2. 내부 키로 GET /sales/daily → 최근 365일(어제까지) 메뉴별 일 판매. 판매가 없는 날은 행이 없어서 0 으로 채운다
3. 학습 데이터 = 아티제 형식 가상 매장 10곳(artisee_like_sales.generate, 어제까지) + 이 매장 실제 판매(매장 번호 REAL_STORE_KEY)
   → 글로벌 LightGBM(calendar 피처) 하나로 학습. 이 매장 판매가 짧아도 가상 매장들과 공통 패턴(요일·분류별 수준)을 나눠 쓴다
4. 이 매장 메뉴 7일 예측 (예측 구간 = 분위수 10%, 90% 모델)
   - 실제 판매 기록이 없는 메뉴는 가상 데모 매장(store_id=1, 데모 매장과 같은 규모)의 예측을 쓰고 is_cold_start=true
   - 판매 기록이 COLD_START_DAYS(14일 = 요일마다 2번) 미만인 메뉴도 is_cold_start=true
     (글로벌 모델이라 짧은 기록도 학습에 쓰지만, 요일 패턴을 거의 못 본 상태라 화면에 표시)
5. 메뉴 이름 → 서버 menu_id. model_version 은 고정 버전(MODEL_VERSION) → 매일 같은 버전에 덮어쓴다
   (forecasts 는 (menu_id, target_date, model_version_id) 유니크). 피처·코드가 바뀔 때만 MODEL_VERSION 을 올린다
6. data/simulated/daily_forecast.json 저장 (ai-batch 컨테이너와 서버가 같이 쓰는 폴더)

환경변수 (값은 출력하지 않는다. 코드에 적지 않는다)
    ORDERFIT_SERVER      서버 주소 (기본 http://localhost:8000, --server 로도 지정)
    DEMO_EMAIL / DEMO_PASSWORD   사장님 계정 (매장 id, 메뉴 목록)
    INTERNAL_API_TOKEN   내부 키 (판매 조회). 없으면 현재 폴더 .env 의 같은 키

실행 (ai-module 폴더에서):
    python -m src.batch.daily_forecast
    python -m src.batch.daily_forecast --server http://43.202.249.225:8000 --out data/simulated/daily_forecast.json
"""
import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

from src.models.payload import make_model_version, to_bulk_payloads
from src.models.predict_demo import DEMO_STORE_ID, predict_lgbm, to_qty
from src.simulation.artisee_like_sales import generate as generate_virtual_sales

KST = timezone(timedelta(hours=9))
API = "/api/v1"

MODEL_NAME = "menu_demand_lgbm_global"  # 서비스 모델 (#104, 초안이 쓰는 모델)
ALGORITHM = "lightgbm"
MODEL_VERSION = "calendar-v1"           # 고정 버전. 피처·학습 방식이 바뀌면 올린다 (예: #139 반영 시 calendar-v2)
METRICS_PATH = "reports/model_comparison/maven/model_metrics.json"  # 비교 실험 점수 (#107 형식)

HISTORY_DAYS = 365      # 서버에서 가져올 판매 기간 (어제까지)
COLD_START_DAYS = 14    # 판매 기록이 이보다 짧은 메뉴는 is_cold_start=true (요일마다 2번은 봐야 요일 패턴을 안다고 봄)
REAL_STORE_KEY = 1000   # 학습 데이터 안에서 이 매장을 부르는 번호 (가상 매장 1~10 과 겹치지 않게)
VIRTUAL_STORES = 10
VIRTUAL_SEED = 92       # artisee_like_sales.py 기본값과 같음


class BatchError(Exception):
    """어느 단계에서 멈췄는지와 이유."""

    def __init__(self, stage: str, message: str):
        super().__init__(f"[{stage}] {message}")


# ---------------------------------------------------------------- 서버 호출

def read_internal_token() -> Optional[str]:
    """환경변수 INTERNAL_API_TOKEN, 없으면 현재 폴더 .env (run_forecast_pipeline.py 와 같은 방식)."""
    token = os.getenv("INTERNAL_API_TOKEN")
    if token:
        return token
    env_file = Path(".env")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key.strip() == "INTERNAL_API_TOKEN" and value.strip():
                return value.strip().strip('"').strip("'")
    return None


def _check(res: requests.Response, stage: str):
    if res.status_code >= 400:
        try:
            detail = res.json().get("detail", res.text[:300])
        except ValueError:
            detail = res.text[:300]
        raise BatchError(stage, f"HTTP {res.status_code}: {detail}")
    return res.json()


def login(session: requests.Session, server: str, email: str, password: str) -> dict:
    res = session.post(f"{server}{API}/auth/login", data={"username": email, "password": password}, timeout=30)
    if res.status_code == 401:
        raise BatchError("1/4 서버 정보", "사장님 이메일 또는 비밀번호가 올바르지 않습니다.")
    return {"Authorization": f"Bearer {_check(res, '1/4 서버 정보')['access_token']}"}


def fetch_store_and_menus(session: requests.Session, server: str, headers: dict) -> tuple[int, dict[str, int]]:
    """(매장 id, {판매 중인 메뉴 이름: menu_id})."""
    store_id = int(_check(session.get(f"{server}{API}/stores/me", headers=headers, timeout=30), "1/4 서버 정보")["id"])
    menus = _check(session.get(f"{server}{API}/menus/", headers=headers, timeout=30), "1/4 서버 정보")
    active = {str(m["name"]).strip(): int(m["id"]) for m in menus if m.get("is_active", True)}
    if not active:
        raise BatchError("1/4 서버 정보", "매장에 판매 중인 메뉴가 없습니다.")
    return store_id, active


def fetch_daily_sales(session: requests.Session, server: str, token: str, store_id: int,
                      start: date, end: date) -> pd.DataFrame:
    """GET /sales/daily → (menu_id, sale_date, quantity). 판매가 없는 날은 행이 없다."""
    res = session.get(
        f"{server}{API}/sales/daily",
        params={"store_id": store_id, "from": start.isoformat(), "to": end.isoformat()},
        headers={"X-Internal-Token": token}, timeout=60,
    )
    rows = _check(res, "2/4 판매 조회")
    df = pd.DataFrame(rows, columns=["store_id", "menu_id", "menu_name", "sale_date", "quantity"])
    if df.empty:
        return df[["menu_id", "sale_date", "quantity"]]
    df["menu_id"] = df["menu_id"].astype(int)
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["quantity"] = df["quantity"].astype(float)
    return df[["menu_id", "sale_date", "quantity"]]


# ---------------------------------------------------------------- 학습 데이터

def build_real_daily(sales: pd.DataFrame, menu_ids: dict[str, int], yesterday: date) -> tuple[pd.DataFrame, dict[str, int]]:
    """서버 판매 → 학습 형식 (store_id=REAL_STORE_KEY, category=메뉴 이름, sale_date, quantity).

    판매 중인 메뉴만. 매장의 첫 판매일부터 어제까지 판매 없는 날은 0.
    반환: (일별 데이터, {메뉴 이름: 판매 기록 일수})
    """
    name_of = {mid: name for name, mid in menu_ids.items()}
    sales = sales[sales["menu_id"].isin(name_of)]
    if sales.empty:
        return pd.DataFrame(columns=["store_id", "category", "sale_date", "quantity"]), {}

    first = sales["sale_date"].min()
    dates = pd.date_range(first, pd.Timestamp(yesterday), freq="D")
    names = sorted({name_of[m] for m in sales["menu_id"].unique()})
    grid = pd.MultiIndex.from_product([names, dates], names=["category", "sale_date"]).to_frame(index=False)
    totals = (
        sales.assign(category=sales["menu_id"].map(name_of))
        .groupby(["category", "sale_date"], as_index=False)["quantity"].sum()
    )
    daily = grid.merge(totals, on=["category", "sale_date"], how="left").fillna({"quantity": 0})
    daily.insert(0, "store_id", REAL_STORE_KEY)

    # 메뉴별 판매 기록 일수 = 그 메뉴 첫 판매일부터 어제까지
    first_by_menu = sales.assign(category=sales["menu_id"].map(name_of)).groupby("category")["sale_date"].min()
    history = {name: (pd.Timestamp(yesterday) - d).days + 1 for name, d in first_by_menu.items()}
    return daily, history


def build_training_data(real_daily: pd.DataFrame, yesterday: date) -> pd.DataFrame:
    virtual = generate_virtual_sales(VIRTUAL_STORES, HISTORY_DAYS, yesterday, VIRTUAL_SEED)
    data = pd.concat([virtual, real_daily], ignore_index=True)
    data["sale_date"] = pd.to_datetime(data["sale_date"])
    return data


# ---------------------------------------------------------------- 예측

def forecast_store(data: pd.DataFrame, menu_ids: dict[str, int], history: dict[str, int], days: int) -> pd.DataFrame:
    """이 매장 메뉴별 days 일 예측 (category, sale_date, predicted, lower_qty, upper_qty, is_cold_start)."""
    parts = []
    if history:
        real = predict_lgbm(data, REAL_STORE_KEY, days)
        real["is_cold_start"] = real["category"].map(lambda c: history.get(c, 0) < COLD_START_DAYS)
        parts.append(real)

    missing = [name for name in menu_ids if name not in history]
    if missing:
        # 판매 기록이 없는 메뉴: 데모 매장과 같은 규모의 가상 매장 예측으로 대신 (콜드 스타트)
        proxy = predict_lgbm(data, DEMO_STORE_ID, days)
        proxy = proxy[proxy["category"].isin(missing)].copy()
        proxy["is_cold_start"] = True
        parts.append(proxy)
        skipped = sorted(set(missing) - set(proxy["category"]))
        if skipped:
            # 판매 기록도 없고 가상 매장 소분류에도 없는 메뉴 → 예측 없음 (서버 초안의 skipped_menus 로 보임)
            print(f"경고: 판매 기록이 없고 학습 데이터에도 없는 메뉴 {len(skipped)}개는 예측하지 않습니다: {', '.join(skipped)}",
                  file=sys.stderr)
    if not parts:
        raise BatchError("3/4 예측", "예측할 메뉴가 없습니다.")
    return pd.concat(parts, ignore_index=True)


def to_payload(result: pd.DataFrame, store_id: int, menu_ids: dict[str, int], metrics: Optional[dict]) -> dict:
    names = result["category"].astype(str)
    rows = pd.DataFrame({
        "store_id": store_id,
        "menu_id": names.map(menu_ids).astype(int).to_numpy(),
        "ds": pd.to_datetime(result["sale_date"]).dt.strftime("%Y-%m-%d").to_numpy(),
        "predicted_qty": result["predicted"].map(to_qty).to_numpy(),
        "lower_qty": result["lower_qty"].map(to_qty).to_numpy(),
        "upper_qty": result["upper_qty"].map(to_qty).to_numpy(),
        "is_cold_start": result["is_cold_start"].astype(bool).to_numpy(),
    }).sort_values(["menu_id", "ds"])
    model_version = make_model_version(name=MODEL_NAME, algorithm=ALGORITHM, version=MODEL_VERSION, metrics=metrics)
    return to_bulk_payloads(rows, model_version)[0]


def load_metrics(path: str) -> Optional[dict]:
    """비교 실험 점수 (없으면 None → 서버에는 빈 metrics). 배치를 멈추지는 않는다."""
    file = Path(path)
    if not file.exists():
        print(f"경고: {path} 가 없어 metrics 없이 적재 바디를 만듭니다.", file=sys.stderr)
        return None
    return json.loads(file.read_text(encoding="utf-8")).get(MODEL_NAME)


# ---------------------------------------------------------------- 실행

def run(args: argparse.Namespace, session: requests.Session) -> dict:
    email, password = os.getenv("DEMO_EMAIL"), os.getenv("DEMO_PASSWORD")
    token = read_internal_token()
    if not email or not password:
        raise BatchError("준비", "환경변수 DEMO_EMAIL / DEMO_PASSWORD 가 필요합니다.")
    if not token:
        raise BatchError("준비", "환경변수 INTERNAL_API_TOKEN 이 필요합니다 (서버 .env 와 같은 값).")
    server = args.server.rstrip("/")
    today = datetime.now(KST).date()
    yesterday = today - timedelta(days=1)

    # 1. 매장·메뉴
    headers = login(session, server, email, password)
    store_id, menu_ids = fetch_store_and_menus(session, server, headers)
    print(f"[1/4] 서버 정보: 매장 {store_id}, 판매 중인 메뉴 {len(menu_ids)}개")

    # 2. 실제 판매
    sales = fetch_daily_sales(session, server, token, store_id, yesterday - timedelta(days=HISTORY_DAYS - 1), yesterday)
    real_daily, history = build_real_daily(sales, menu_ids, yesterday)
    if history:
        print(f"[2/4] 판매 조회: {len(sales)}행, 메뉴 {len(history)}개, "
              f"{real_daily['sale_date'].min().date()} ~ {yesterday} (판매 없는 날 0 으로 채움)")
    else:
        print("[2/4] 판매 조회: 판매 기록이 없습니다 → 모든 메뉴를 가상 데모 매장 기준으로 예측 (콜드 스타트)")

    # 3. 학습·예측
    data = build_training_data(real_daily, yesterday)
    result = forecast_store(data, menu_ids, history, args.days)
    cold = sorted(result.loc[result["is_cold_start"], "category"].unique())
    print(f"[3/4] 예측: {today} ~ {today + timedelta(days=args.days - 1)}, 메뉴 {result['category'].nunique()}개"
          + (f" (콜드 스타트 {len(cold)}개: {', '.join(cold)})" if cold else ""))

    # 4. 적재 바디 저장
    payload = to_payload(result, store_id, menu_ids, load_metrics(args.metrics))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[4/4] 저장: {out} ({len(payload['items'])}건, 모델 {MODEL_NAME} {MODEL_VERSION})")
    return {"store_id": store_id, "items": len(payload["items"]), "cold_start_menus": cold, "file": str(out)}


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="매일 예측 배치: 서버 판매 → LightGBM → 적재 바디 JSON (#149)")
    parser.add_argument("--server", default=os.getenv("ORDERFIT_SERVER", "http://localhost:8000"),
                        help="서버 주소 (기본: 환경변수 ORDERFIT_SERVER 또는 http://localhost:8000)")
    parser.add_argument("--out", default="data/simulated/daily_forecast.json", help="적재 바디 저장 경로")
    parser.add_argument("--days", type=int, default=7, help="예측 일수")
    parser.add_argument("--metrics", default=METRICS_PATH, help="비교 실험 metrics (#107 형식)")
    args = parser.parse_args(argv)
    try:
        with requests.Session() as session:
            run(args, session)
    except BatchError as e:
        print(f"실패 {e}", file=sys.stderr)
        return 1
    except requests.RequestException as e:
        print(f"실패 [연결] 서버({args.server})에 연결할 수 없습니다: {type(e).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
