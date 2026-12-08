"""예측 파이프라인 실행 스크립트 (#91): 파일 → 적재 → 초안 생성을 실제 API(TestClient)로 끝까지 확인."""
import json

import pytest

from app.core.config import settings
from app.models.forecast import Forecast
from scripts.run_forecast_pipeline import main
from scripts.seed_demo import MENUS, seed_demo
from tests.conftest import TestingSession

EMAIL = "demo@orderfit.com"
PASSWORD = "demo-pass-1234"
TOKEN = "pipeline-test-internal-token"
LOGIN = ["--email", EMAIL, "--password", PASSWORD]


@pytest.fixture()
def demo(client, monkeypatch, tmp_path):
    """시드된 데모 매장 + 내부 키 설정. 실제 server/.env 를 읽지 않게 임시 폴더에서 실행."""
    monkeypatch.setattr(settings, "INTERNAL_API_TOKEN", TOKEN)
    monkeypatch.setenv("INTERNAL_API_TOKEN", TOKEN)
    monkeypatch.chdir(tmp_path)
    db = TestingSession()
    seed_demo(db, EMAIL, PASSWORD)
    db.close()
    return client


def forecast_count() -> int:
    db = TestingSession()
    try:
        return db.query(Forecast).count()
    finally:
        db.close()


def make_dummy(client, tmp_path, days: int = 7):
    path = tmp_path / "dummy.json"
    assert main(["--make-dummy", str(path), "--days", str(days), *LOGIN], client=client) == 0
    return path, json.loads(path.read_text(encoding="utf-8"))


def test_dummy_file_uses_demo_store_menus(demo, tmp_path):
    path, body = make_dummy(demo, tmp_path, days=3)
    assert body["model_version"]["algorithm"] == "dummy"
    assert len({i["menu_id"] for i in body["items"]}) == len(MENUS)
    assert len(body["items"]) == len(MENUS) * 3
    for item in body["items"]:
        assert item["lower_qty"] <= item["predicted_qty"] <= item["upper_qty"]
    assert forecast_count() == 0  # 더미 생성은 적재하지 않는다


def test_pipeline_end_to_end_and_rerun_overwrites(demo, tmp_path, capsys):
    path, body = make_dummy(demo, tmp_path)
    capsys.readouterr()

    assert main(["--file", str(path), *LOGIN], client=demo) == 0
    out = capsys.readouterr().out
    assert f"새로 {len(body['items'])}건, 덮어씀 0건" in out
    assert "초안 id" in out and "품목" in out and "원" in out
    assert "예측이 없어 빠진 메뉴" not in out
    assert forecast_count() == len(body["items"])

    # 같은 파일로 다시 실행 → 덮어쓰기, 행 수 그대로, 같은 날 대기 초안 갱신
    assert main(["--file", str(path), *LOGIN], client=demo) == 0
    out = capsys.readouterr().out
    assert f"새로 0건, 덮어씀 {len(body['items'])}건" in out
    assert "오늘 대기 초안 갱신" in out
    assert forecast_count() == len(body["items"])


def test_print_summary_json_last_line(demo, tmp_path, capsys):
    """--print-summary-json: 성공하면 마지막 줄이 SUMMARY_JSON {...} (run_daily_forecast.sh 가 읽음, #149)."""
    path, body = make_dummy(demo, tmp_path)
    capsys.readouterr()

    assert main(["--file", str(path), *LOGIN, "--print-summary-json"], client=demo) == 0
    last = capsys.readouterr().out.strip().splitlines()[-1]
    prefix, _, raw = last.partition(" ")
    summary = json.loads(raw)
    assert prefix == "SUMMARY_JSON"
    assert summary["inserted"] + summary["updated"] == len(body["items"])
    assert isinstance(summary["created"], bool)  # 데모 시드에 오늘 대기 초안이 있으면 갱신(false)
    assert summary["draft_id"] is not None and summary["item_count"] > 0

    # 옵션이 없으면 출력하지 않는다
    assert main(["--file", str(path), *LOGIN], client=demo) == 0
    assert "SUMMARY_JSON" not in capsys.readouterr().out


def test_print_summary_json_not_printed_on_failure(demo, capsys):
    assert main(["--file", "x.json", "--email", EMAIL, "--password", "wrong-pass", "--print-summary-json"], client=demo) == 1
    assert "SUMMARY_JSON" not in capsys.readouterr().out


def test_pipeline_draft_has_items_and_amount(demo, tmp_path):
    from scripts.run_forecast_pipeline import parse_args, run

    path, _ = make_dummy(demo, tmp_path)
    summary = run(parse_args(["--file", str(path), *LOGIN]), demo, out=lambda *_: None)
    assert summary["draft_id"] is not None
    assert summary["item_count"] > 0
    assert summary["total_amount"] > 0
    assert summary["skipped_menus"] == []


def test_csv_input_with_model_args(demo, tmp_path):
    _, body = make_dummy(demo, tmp_path, days=2)
    csv_path = tmp_path / "forecast.csv"
    lines = ["menu_id,ds,predicted_qty,lower_qty,upper_qty,is_cold_start"]
    for i, item in enumerate(body["items"]):
        lower = "" if i == 0 else item["lower_qty"]  # 구간은 비워도 됨
        lines.append(f"{item['menu_id']},{item['ds']},{item['predicted_qty']},{lower},{item['upper_qty']},false")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    args = ["--file", str(csv_path), "--model-version", "2026.12.03", "--algorithm", "lightgbm", *LOGIN]
    assert main(args, client=demo) == 0
    assert forecast_count() == len(body["items"])

    headers = {"Authorization": f"Bearer {demo.post('/api/v1/auth/login', data={'username': EMAIL, 'password': PASSWORD}).json()['access_token']}"}
    rows = demo.get("/api/v1/forecasts/", headers=headers).json()
    assert rows and {r["model_version"] for r in rows} == {"2026.12.03"}


def test_store_mismatch_stops_before_upload(demo, tmp_path, capsys):
    path, body = make_dummy(demo, tmp_path)
    body["store_id"] += 999
    path.write_text(json.dumps(body), encoding="utf-8")
    capsys.readouterr()

    assert main(["--file", str(path), *LOGIN], client=demo) == 1
    assert "[1/3 파일]" in capsys.readouterr().err
    assert forecast_count() == 0


def test_invalid_menu_id_reports_upload_stage(demo, tmp_path, capsys):
    path, body = make_dummy(demo, tmp_path, days=1)
    body["items"][0]["menu_id"] = 99999
    path.write_text(json.dumps(body), encoding="utf-8")
    capsys.readouterr()

    assert main(["--file", str(path), *LOGIN], client=demo) == 1
    err = capsys.readouterr().err
    assert "[2/3 적재] HTTP 400" in err and "99999" in err
    assert forecast_count() == 0  # 하나라도 실패하면 전체 취소


def test_missing_token_and_secrets_never_printed(demo, tmp_path, monkeypatch, capsys):
    path, _ = make_dummy(demo, tmp_path)
    monkeypatch.delenv("INTERNAL_API_TOKEN")
    capsys.readouterr()
    assert main(["--file", str(path), *LOGIN], client=demo) == 1
    assert "[준비]" in capsys.readouterr().err

    monkeypatch.setenv("INTERNAL_API_TOKEN", TOKEN)
    assert main(["--file", str(path), *LOGIN], client=demo) == 0
    captured = capsys.readouterr()
    for secret in (TOKEN, PASSWORD):
        assert secret not in captured.out + captured.err


def test_wrong_password(demo, capsys):
    assert main(["--file", "x.json", "--email", EMAIL, "--password", "wrong-pass"], client=demo) == 1
    assert "[로그인]" in capsys.readouterr().err
