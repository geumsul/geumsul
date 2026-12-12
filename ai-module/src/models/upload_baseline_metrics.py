"""기준선(지난주 같은 요일) 지표만 서버에 등록 (#181).

예측 성능 화면에서 기준선을 Prophet·LightGBM 과 같이 비교하려고, 기준선의 백테스트 지표만 올린다.
    POST /api/v1/model-versions/  (헤더 X-Internal-Token, 서버 #180·#187)
    - 예측 행은 올리지 않는다. /forecasts/bulk 로 올리면 활성 모델로 forecasts 에 들어가 초안 계산에 섞일 수 있다.
    - 같은 name + version 으로 다시 보내면 덮어써서 여러 번 실행해도 안전하다.
    - activate=true 면 같은 이름의 예전 버전은 꺼지고 이 버전이 켜진다.

지표는 compare_models.py 가 만든 model_metrics.json 의 menu_demand_naive_lag7 을 그대로 쓴다
(Prophet·LightGBM 과 같은 실행이라 test_period·backtest_sample 날짜가 같다).

환경변수 (값은 출력하지 않는다. 코드에 적지 않는다)
    ORDERFIT_SERVER      서버 주소 (기본 http://localhost:8000, --server 로도 지정)
    INTERNAL_API_TOKEN   내부 키. 없으면 현재 폴더 .env 의 같은 키

실행 (ai-module 폴더에서):
    python -m src.models.compare_models                       # model_metrics.json 만들기 (이미 있으면 생략)
    python -m src.models.upload_baseline_metrics --dry-run    # 보낼 바디만 확인 (서버에 안 보냄)
    python -m src.models.upload_baseline_metrics              # 등록
    python -m src.models.upload_baseline_metrics --server http://43.202.249.225:8000
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests

API = "/api/v1"
MODEL_NAME = "menu_demand_naive_lag7"  # 화면(#182)이 이 이름으로 찾는다
ALGORITHM = "naive"
VERSION = "backtest-v1"                # 고정 버전 → 다시 보내면 덮어씀
BACKTEST_SAMPLE_MAX = 60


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


def build_body(metrics_path: str) -> dict:
    path = Path(metrics_path)
    if not path.exists():
        raise SystemExit(f"{metrics_path} 가 없습니다. 먼저 python -m src.models.compare_models 를 실행하세요.")
    all_metrics = json.loads(path.read_text(encoding="utf-8"))
    if MODEL_NAME not in all_metrics:
        raise SystemExit(f"{metrics_path} 에 {MODEL_NAME} 가 없습니다. compare_models.py 를 #181 버전으로 다시 실행하세요.")
    metrics = all_metrics[MODEL_NAME]
    if len(metrics.get("backtest_sample", [])) > BACKTEST_SAMPLE_MAX:
        raise SystemExit(f"backtest_sample 이 {BACKTEST_SAMPLE_MAX}개를 넘습니다 (서버 422).")
    return {
        "name": MODEL_NAME,
        "version": VERSION,
        "algorithm": ALGORITHM,
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "activate": True,
        "metrics": metrics,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="기준선 지표만 서버에 등록 (#181)")
    parser.add_argument("--server", default=os.getenv("ORDERFIT_SERVER", "http://localhost:8000"),
                        help="서버 주소 (기본: 환경변수 ORDERFIT_SERVER 또는 http://localhost:8000)")
    parser.add_argument("--metrics", default="reports/model_comparison/maven/model_metrics.json",
                        help="compare_models.py 가 만든 metrics (#107 형식)")
    parser.add_argument("--dry-run", action="store_true", help="서버에 보내지 않고 바디 요약만 출력")
    args = parser.parse_args(argv)

    body = build_body(args.metrics)
    m = body["metrics"]
    print(f"보낼 내용: {body['name']} {body['version']} ({body['algorithm']}) — "
          f"dataset {m.get('dataset')}, WAPE {m.get('wape')}, MAE {m.get('mae')}, "
          f"검증 {m['test_period']['from']} ~ {m['test_period']['to']}, backtest_sample {len(m['backtest_sample'])}개")
    if args.dry_run:
        print("--dry-run: 서버에 보내지 않았습니다.")
        return 0

    token = read_internal_token()
    if not token:
        print("실패 [준비] 환경변수 INTERNAL_API_TOKEN 이 필요합니다 (서버 .env 와 같은 값).", file=sys.stderr)
        return 1
    server = args.server.rstrip("/")
    try:
        res = requests.post(f"{server}{API}/model-versions/", json=body,
                            headers={"X-Internal-Token": token}, timeout=30)
    except requests.RequestException as e:
        print(f"실패 [연결] 서버({server})에 연결할 수 없습니다: {type(e).__name__}", file=sys.stderr)
        return 1
    if res.status_code >= 400:
        hint = {401: "내부 키가 없거나 틀림", 503: "서버에 내부 키가 설정 안 됨", 404: "서버에 API 가 아직 배포 안 됨",
                422: "형식 오류"}.get(res.status_code, "")
        print(f"실패 [등록] HTTP {res.status_code} {hint}: {res.text[:300]}", file=sys.stderr)
        return 1
    saved = res.json()
    print(f"등록 완료: id {saved.get('id')}, {saved.get('name')} {saved.get('version')}, 활성 {saved.get('is_active')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
