"""서버 적재 바디 만들기 (POST /api/v1/forecasts/bulk) — 배치에서 쓰는 가벼운 버전 (#149).

prophet_predictor.py(#72)의 make_model_version / to_bulk_payloads 와 같은 형식이다.
prophet_predictor.py 는 맨 위에서 prophet 을 import 해서, 매일 배치 컨테이너(requirements-batch.txt, prophet 없음)에서는
그 파일을 불러올 수 없다. 그래서 적재 바디 함수만 이 파일로 옮겼다. (#72 코드는 수정하지 않음)
"""
from datetime import datetime, timezone
from typing import Optional

import pandas as pd


def make_model_version(
    name: str, algorithm: str, version: Optional[str] = None, metrics: Optional[dict] = None, activate: bool = True
) -> dict:
    """적재 API 의 model_version. version 을 안 주면 오늘 날짜(UTC, 예: 2026.12.10)."""
    now = datetime.now(timezone.utc)
    return {
        "name": name,
        "version": version or now.strftime("%Y.%m.%d"),
        "algorithm": algorithm,
        "metrics": metrics or {},
        "trained_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "activate": activate,
    }


def _to_json_number(val) -> Optional[float]:
    # Decimal·문자열은 JSON 숫자로 (이미 소수 3자리로 맞춰져 있음)
    return None if val is None or pd.isna(val) else float(val)


def to_bulk_payloads(forecast_df: pd.DataFrame, model_version: dict) -> list[dict]:
    """예측 결과(store_id, menu_id, ds, predicted_qty, lower_qty, upper_qty, is_cold_start) → 매장별 적재 바디 목록."""
    payloads = []
    for store_id, store_df in forecast_df.groupby("store_id"):
        items = [
            {
                "menu_id": int(row.menu_id),
                "ds": str(row.ds),
                "predicted_qty": _to_json_number(row.predicted_qty),
                "lower_qty": _to_json_number(row.lower_qty),
                "upper_qty": _to_json_number(row.upper_qty),
                "is_cold_start": bool(row.is_cold_start),
            }
            for row in store_df.itertuples(index=False)
        ]
        payloads.append({"store_id": int(store_id), "model_version": model_version, "items": items})
    return payloads
