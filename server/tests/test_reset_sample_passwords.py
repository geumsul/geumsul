"""샘플 계정 비밀번호 재설정 스크립트 (#197)."""
import pytest

import scripts.reset_sample_passwords as reset_script
from app.models.user import User
from scripts.reset_sample_passwords import main
from tests.conftest import TestingSession
from tests.utils import DEFAULT_PASSWORD

NEW_PASSWORD = "new-sample-pass-5678"
SAMPLE_EMAILS = ["sample01@example.com", "sample02@example.com"]
# 대상이 아닌 계정: 데모 계정, 31번, 비슷하지만 다른 이메일
OTHER_EMAILS = ["cafe-demo2@orderfit.com", "sample31@example.com", "xsample01@example.com", "sample01@example.co.kr"]


@pytest.fixture()
def accounts(client, monkeypatch):
    """샘플 2개 + 다른 계정 4개를 가입시키고, 스크립트가 테스트 DB 를 쓰게 한다."""
    for email in SAMPLE_EMAILS + OTHER_EMAILS:
        res = client.post("/api/v1/auth/signup", json={"email": email, "password": DEFAULT_PASSWORD, "name": "테스트"})
        assert res.status_code == 201, res.text
    monkeypatch.setattr("app.db.session.SessionLocal", TestingSession)
    monkeypatch.delenv("SAMPLE_PASSWORD", raising=False)
    return client


def can_login(client, email: str, password: str) -> bool:
    return client.post("/api/v1/auth/login", data={"username": email, "password": password}).status_code == 200


def hashes() -> dict[str, str]:
    with TestingSession() as db:
        return {u.email: u.hashed_password for u in db.query(User).all()}


def test_only_sample_accounts_change(accounts, monkeypatch, capsys):
    before = hashes()
    monkeypatch.setenv("SAMPLE_PASSWORD", NEW_PASSWORD)

    assert main([]) == 0

    out = capsys.readouterr()
    assert "변경 2개 / 없음 28개" in out.out
    assert NEW_PASSWORD not in out.out + out.err
    after = hashes()
    for email in SAMPLE_EMAILS:
        assert after[email] != before[email]
        assert can_login(accounts, email, NEW_PASSWORD)
        assert not can_login(accounts, email, DEFAULT_PASSWORD)
    for email in OTHER_EMAILS:
        assert after[email] == before[email]
        assert can_login(accounts, email, DEFAULT_PASSWORD)


def test_getpass_input(accounts, monkeypatch, capsys):
    monkeypatch.setattr(reset_script.getpass, "getpass", lambda prompt="": NEW_PASSWORD)

    assert main([]) == 0

    assert NEW_PASSWORD not in capsys.readouterr().out
    assert can_login(accounts, SAMPLE_EMAILS[0], NEW_PASSWORD)


def test_getpass_mismatch_is_rejected(accounts, monkeypatch):
    answers = iter([NEW_PASSWORD, NEW_PASSWORD + "x"])
    monkeypatch.setattr(reset_script.getpass, "getpass", lambda prompt="": next(answers))
    before = hashes()

    with pytest.raises(SystemExit):
        main([])

    assert hashes() == before


@pytest.mark.parametrize("password", ["short", "x" * 65])
def test_password_rule_is_checked(accounts, monkeypatch, capsys, password):
    monkeypatch.setenv("SAMPLE_PASSWORD", password)
    before = hashes()

    with pytest.raises(SystemExit):
        main([])

    out = capsys.readouterr()
    assert "규칙" in out.err
    assert password not in out.out + out.err
    assert hashes() == before


def test_no_password_is_rejected(accounts, monkeypatch):
    monkeypatch.setattr(reset_script.getpass, "getpass", lambda prompt="": "")
    before = hashes()

    with pytest.raises(SystemExit):
        main([])

    assert hashes() == before


def test_dry_run_does_not_change(accounts, capsys):
    before = hashes()

    assert main(["--dry-run"]) == 0

    assert "대상 계정 2개" in capsys.readouterr().out
    assert hashes() == before


def test_failure_rolls_back_everything(accounts, monkeypatch, capsys):
    """두 번째 계정에서 실패하면 첫 번째 계정도 바뀌지 않는다."""
    from sqlalchemy.exc import SQLAlchemyError

    calls = {"n": 0}
    real_hash = reset_script.hash_password

    def flaky_hash(plain: str) -> str:
        calls["n"] += 1
        if calls["n"] == 2:
            raise SQLAlchemyError("테스트용 실패")
        return real_hash(plain)

    monkeypatch.setattr(reset_script, "hash_password", flaky_hash)
    monkeypatch.setenv("SAMPLE_PASSWORD", NEW_PASSWORD)
    before = hashes()

    assert main([]) == 1

    assert "아무것도 바뀌지 않았습니다" in capsys.readouterr().err
    assert hashes() == before
    assert can_login(accounts, SAMPLE_EMAILS[0], DEFAULT_PASSWORD)
