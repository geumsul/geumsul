"""예측 파이프라인 실행 (#91) — 예측 파일 → 적재 → 발주 초안 생성 → 결과 요약.

단계
1. 예측 결과 파일 읽기 (#84 형식 JSON, 또는 items 만 담은 CSV)
2. POST /api/v1/forecasts/bulk 로 적재 (X-Internal-Token)
3. 사장님 계정으로 로그인해서 POST /api/v1/order-drafts/generate 호출
4. 결과 요약 출력: 적재 건수, 초안 id, 품목 수, 총 금액

실행 (server/ 폴더에서. 키·비밀번호는 환경변수 또는 인자로, 코드에 적지 않는다)
    $env:INTERNAL_API_TOKEN="..."; $env:DEMO_EMAIL="demo@example.com"; $env:DEMO_PASSWORD="..."
    python -m scripts.run_forecast_pipeline --file forecast.json
    python -m scripts.run_forecast_pipeline --file forecast.csv --model-version 2026.12.03 --algorithm lightgbm
    python -m scripts.run_forecast_pipeline --server https://orderfit.duckdns.org --file forecast.json

매일 자동 실행(scripts/run_daily_forecast.sh, #149)용: 끝에 결과를 JSON 한 줄로 출력
    python -m scripts.run_forecast_pipeline --file forecast.json --print-summary-json
    → 마지막 줄 "SUMMARY_JSON {"inserted": 42, "updated": 0, "draft_id": 7, "created": true, "item_count": 5, ...}"

데모 매장 메뉴 기준 더미 예측 파일 만들기 (오늘부터 N일, 시드 판매량 × 요일 배수)
    python -m scripts.run_forecast_pipeline --make-dummy forecast_dummy.json --days 7

파일 형식
- JSON: POST /forecasts/bulk 바디 그대로 {"store_id", "model_version": {...}, "items": [...]}
- CSV : 헤더 menu_id, ds, predicted_qty, lower_qty, upper_qty, is_cold_start (lower/upper/is_cold_start 는 비워도 됨)
        store_id 는 로그인한 사장님 매장, model_version 은 --model-* 인자로 채운다

토큰·비밀번호는 출력하지 않는다. 파일의 store_id 가 로그인한 사장님 매장과 다르면 적재 전에 멈춘다.
"""
import argparse
import csv
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import httpx

API = "/api/v1"
DEFAULT_SERVER = "http://localhost:8000"
KST = timezone(timedelta(hours=9))
DEFAULT_MODEL_NAME = "menu_demand"


class PipelineError(Exception):
    """어느 단계에서 멈췄는지와 이유."""

    def __init__(self, stage: str, message: str):
        super().__init__(f"[{stage}] {message}")
        self.stage = stage
        self.message = message


def _detail(res: httpx.Response) -> str:
    """에러 응답의 detail (없으면 본문 앞부분)."""
    try:
        body = res.json()
    except ValueError:
        return res.text[:300]
    detail = body.get("detail", body) if isinstance(body, dict) else body
    return detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)


def _check(res: httpx.Response, stage: str) -> Any:
    if res.status_code >= 400:
        raise PipelineError(stage, f"HTTP {res.status_code}: {_detail(res)}")
    return res.json()


def read_internal_token() -> Optional[str]:
    """환경변수 INTERNAL_API_TOKEN, 없으면 현재 폴더 .env 의 같은 키 (값은 출력하지 않는다)."""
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


# ---------- 1. 파일 읽기 ----------

def _optional(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


def read_forecast_file(path: Path) -> dict:
    """JSON 이면 적재 바디 그대로, CSV 면 {"items": [...]} 만 돌려준다."""
    if not path.exists():
        raise PipelineError("1/3 파일", f"파일이 없습니다: {path}")
    if path.suffix.lower() == ".json":
        try:
            body = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            raise PipelineError("1/3 파일", f"JSON 형식 오류: {e}") from e
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            raise PipelineError("1/3 파일", 'JSON 은 {"store_id", "model_version", "items": [...]} 형식이어야 합니다.')
        return body
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = {"menu_id", "ds", "predicted_qty"} - set(reader.fieldnames or [])
            if missing:
                raise PipelineError("1/3 파일", f"CSV 에 필요한 컬럼이 없습니다: {', '.join(sorted(missing))}")
            items = []
            for line_no, row in enumerate(reader, start=2):
                try:
                    item = {"menu_id": int(row["menu_id"]), "ds": row["ds"].strip(), "predicted_qty": row["predicted_qty"].strip()}
                except (TypeError, ValueError) as e:
                    raise PipelineError("1/3 파일", f"CSV {line_no}번째 줄 menu_id 오류: {e}") from e
                for key in ("lower_qty", "upper_qty"):
                    if _optional(row.get(key)) is not None:
                        item[key] = row[key].strip()
                item["is_cold_start"] = (row.get("is_cold_start") or "").strip().lower() in ("true", "1", "y", "yes")
                items.append(item)
        return {"items": items}
    raise PipelineError("1/3 파일", "확장자는 .json 또는 .csv 여야 합니다.")


def build_body(file_body: dict, store_id: int, args: argparse.Namespace) -> dict:
    """적재 바디 완성. 파일의 store_id 는 로그인한 사장님 매장과 같아야 한다."""
    if not file_body["items"]:
        raise PipelineError("1/3 파일", "예측 행(items)이 없습니다.")
    file_store = file_body.get("store_id")
    if file_store is not None and int(file_store) != store_id:
        raise PipelineError(
            "1/3 파일", f"파일의 store_id({file_store})가 로그인한 사장님 매장({store_id})과 다릅니다. 적재하지 않았습니다."
        )
    model_version = file_body.get("model_version") or {
        "name": args.model_name,
        "version": args.model_version or datetime.now(KST).strftime("%Y.%m.%d"),
        "algorithm": args.algorithm,
        "activate": True,
    }
    return {"store_id": store_id, "model_version": model_version, "items": file_body["items"]}


# ---------- API 호출 ----------

def login(client: httpx.Client, email: str, password: str) -> dict:
    res = client.post(f"{API}/auth/login", data={"username": email, "password": password})
    if res.status_code == 401:
        raise PipelineError("로그인", "이메일 또는 비밀번호가 올바르지 않습니다.")
    token = _check(res, "로그인")["access_token"]
    return {"Authorization": f"Bearer {token}"}


def my_store_id(client: httpx.Client, headers: dict) -> int:
    return _check(client.get(f"{API}/stores/me", headers=headers), "로그인")["id"]


def bulk_upload(client: httpx.Client, body: dict, internal_token: str) -> dict:
    res = client.post(f"{API}/forecasts/bulk", json=body, headers={"X-Internal-Token": internal_token})
    return _check(res, "2/3 적재")


def generate_draft(client: httpx.Client, headers: dict) -> dict:
    return _check(client.post(f"{API}/order-drafts/generate", headers=headers), "3/3 초안 생성")


# ---------- 더미 예측 파일 ----------

def make_dummy(client: httpx.Client, headers: dict, store_id: int, days: int) -> dict:
    """데모 매장 메뉴 기준 더미 예측: 시드의 평일 판매량 × 요일 배수, 구간 ±20%. 오늘(KST)부터 days 일."""
    from scripts.seed_demo import MENUS, weekday_factor  # 데모 시드와 같은 기준 (메뉴 이름 → 평일 판매량·요일 배수)

    spec_by_name = {menu["name"]: menu for menu in MENUS}
    menus = [m for m in _check(client.get(f"{API}/menus/", headers=headers), "더미 생성") if m["is_active"]]
    if not menus:
        raise PipelineError("더미 생성", "매장에 활성 메뉴가 없습니다. 먼저 python -m scripts.seed_demo 를 실행하세요.")
    today = datetime.now(KST).date()
    items = []
    for menu in menus:
        spec = spec_by_name.get(menu["name"], {"daily": 10})
        for offset in range(days):
            ds = today + timedelta(days=offset)
            qty = round(spec["daily"] * weekday_factor(spec, ds.weekday()), 3)
            items.append({
                "menu_id": menu["id"], "ds": ds.isoformat(), "predicted_qty": qty,
                "lower_qty": round(qty * 0.8, 3), "upper_qty": round(qty * 1.2, 3), "is_cold_start": False,
            })
    return {
        "store_id": store_id,
        "model_version": {
            "name": DEFAULT_MODEL_NAME, "version": f"dummy-{today.isoformat()}", "algorithm": "dummy",
            "metrics": None, "trained_at": None, "activate": True,
        },
        "items": items,
    }


# ---------- 실행 ----------

def _won(amount: Optional[int]) -> str:
    return "-" if amount is None else f"{amount:,}원"


def run(args: argparse.Namespace, client: httpx.Client, out=print) -> dict:
    """파이프라인 본체. 요약 dict 를 돌려준다 (테스트용)."""
    if not args.email or not args.password:
        raise PipelineError("준비", "사장님 계정이 필요합니다: --email/--password 또는 환경변수 DEMO_EMAIL/DEMO_PASSWORD")

    headers = login(client, args.email, args.password)
    store_id = my_store_id(client, headers)

    if args.make_dummy:
        body = make_dummy(client, headers, store_id, args.days)
        path = Path(args.make_dummy)
        path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        out(f"더미 예측 파일 저장: {path} (매장 {store_id}, 메뉴 {len({i['menu_id'] for i in body['items']})}개 × {args.days}일 = {len(body['items'])}건)")
        return {"dummy_items": len(body["items"])}

    internal_token = read_internal_token()
    if not internal_token:
        raise PipelineError("준비", "환경변수 INTERNAL_API_TOKEN 이 없습니다 (서버 .env 와 같은 값).")

    # 1. 파일 읽기
    body = build_body(read_forecast_file(Path(args.file)), store_id, args)
    items = body["items"]
    dates = sorted(str(i["ds"]) for i in items)
    out(f"[1/3] 파일 읽기: {args.file} — 매장 {store_id}, 메뉴 {len({i['menu_id'] for i in items})}개, "
        f"{dates[0]} ~ {dates[-1]}, {len(items)}건 (모델 {body['model_version']['name']} {body['model_version']['version']})")

    # 2. 적재
    loaded = bulk_upload(client, body, internal_token)
    out(f"[2/3] 적재: 새로 {loaded['inserted']}건, 덮어씀 {loaded['updated']}건 (model_version_id={loaded['model_version_id']})")

    # 3. 초안 생성
    result = generate_draft(client, headers)
    draft = result.get("draft")
    skipped = [m["menu_name"] for m in result.get("skipped_menus", [])]
    if draft:
        action = "새 초안" if result["created"] else "오늘 대기 초안 갱신"
        out(f"[3/3] 초안 생성: {action} — 초안 id {draft['id']}, 품목 {draft['item_count']}개, 총 {_won(draft['total_amount'])}")
    else:
        out(f"[3/3] 초안 생성: {result['message']}")
    if skipped:
        out(f"      예측이 없어 빠진 메뉴 {len(skipped)}개: {', '.join(skipped)}")

    return {
        "inserted": loaded["inserted"],
        "updated": loaded["updated"],
        "model_version_id": loaded["model_version_id"],
        "draft_id": draft["id"] if draft else None,
        "created": result["created"],
        "item_count": draft["item_count"] if draft else 0,
        "total_amount": draft["total_amount"] if draft else None,
        "skipped_menus": skipped,
    }


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="예측 파일 → 적재 → 발주 초안 생성 (#91)")
    parser.add_argument("--server", default=DEFAULT_SERVER, help=f"서버 주소 (기본: {DEFAULT_SERVER})")
    parser.add_argument("--file", help="예측 결과 파일 (.json: 적재 바디 그대로 / .csv: items)")
    parser.add_argument("--email", default=os.getenv("DEMO_EMAIL"), help="사장님 이메일 (기본: 환경변수 DEMO_EMAIL)")
    parser.add_argument("--password", default=os.getenv("DEMO_PASSWORD"), help="사장님 비밀번호 (기본: 환경변수 DEMO_PASSWORD)")
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME, help="CSV 일 때 모델 종류")
    parser.add_argument("--model-version", help="CSV 일 때 모델 버전 (기본: 오늘 YYYY.MM.DD)")
    parser.add_argument("--algorithm", default="unknown", help="CSV 일 때 알고리즘 (예: prophet, lightgbm)")
    parser.add_argument("--make-dummy", metavar="PATH", help="적재 대신 데모 매장 메뉴 기준 더미 예측 JSON 을 만든다")
    parser.add_argument("--days", type=int, default=7, help="더미 예측 일수 (기본 7)")
    parser.add_argument(
        "--print-summary-json", action="store_true",
        help='성공하면 마지막 줄에 "SUMMARY_JSON {...}" 출력 (run_daily_forecast.sh 가 읽음, #149)',
    )
    args = parser.parse_args(argv)
    if not args.make_dummy and not args.file:
        parser.error("--file 또는 --make-dummy 중 하나는 필요합니다.")
    if args.days < 1:
        parser.error("--days 는 1 이상이어야 합니다.")
    return args


def main(argv: Optional[list[str]] = None, client: Optional[httpx.Client] = None) -> int:
    args = parse_args(argv)
    try:
        if client is not None:
            summary = run(args, client)
        else:
            with httpx.Client(base_url=args.server.rstrip("/"), timeout=60) as http:
                summary = run(args, http)
    except PipelineError as e:
        print(f"실패 {e}", file=sys.stderr)
        return 1
    except httpx.HTTPError as e:
        print(f"실패 [연결] 서버({args.server})에 연결할 수 없습니다: {type(e).__name__}", file=sys.stderr)
        return 1
    if args.print_summary_json:
        print("SUMMARY_JSON " + json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
