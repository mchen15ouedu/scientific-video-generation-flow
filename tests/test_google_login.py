"""Ticket 05: the pipeline's sign-in to the creator's own Google account.

Google is faked at the two doors: the browser sign-in (`_run_flow`) and the
refresh plus "who am I" request to Drive (`_whoami`).
"""

from __future__ import annotations

import json

import pytest

from media_pipeline import google_login
from media_pipeline.paths import load_paths

DESKTOP_CLIENT = {
    "installed": {
        "client_id": "123-abc.apps.googleusercontent.com",
        "project_id": "personal-mode-app",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_secret": "not-a-real-secret",
        "redirect_uris": ["http://localhost"],
    }
}
SIGNED_IN = "2026-12-02T09:00:00-06:00"


class FakeGoogle:
    def __init__(self):
        self.granted = list(google_login.SCOPES)
        self.account = "creator@example.com"
        self.flows: list[tuple[str, tuple[str, ...]]] = []
        self.refresh_token = "refresh-1"
        self.problem: str | None = None

    def run_flow(self, client_file, scopes):
        self.flows.append((str(client_file), tuple(scopes)))
        return {
            "token": "access-1",
            "refresh_token": "refresh-1",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "123-abc.apps.googleusercontent.com",
            "client_secret": "not-a-real-secret",
            "scopes": list(self.granted),
        }

    def whoami(self, credentials):
        if self.problem:
            raise google_login.PipelineError(self.problem)
        return {**credentials, "token": "access-2", "refresh_token": self.refresh_token}, self.account


@pytest.fixture
def google(monkeypatch) -> FakeGoogle:
    fake = FakeGoogle()
    monkeypatch.setattr("media_pipeline.google_login._run_flow", fake.run_flow)
    monkeypatch.setattr("media_pipeline.google_login._whoami", fake.whoami)
    monkeypatch.setattr("media_pipeline.google_login.now", lambda: SIGNED_IN)
    return fake


@pytest.fixture(autouse=True)
def no_google(monkeypatch):
    """A test that did not arrange the `google` fixture never opens a browser or reaches Google."""

    def refuse(*args):
        raise AssertionError("Test tried to sign in to Google or reach it")

    monkeypatch.setattr("media_pipeline.google_login._run_flow", refuse)
    monkeypatch.setattr("media_pipeline.google_login._whoami", refuse)


def write_client(client: dict = DESKTOP_CLIENT):
    path = load_paths().google_client
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(client), encoding="utf-8")
    return path


def at(when: str):
    return lambda: when


def test_login_signs_in_with_the_desktop_client_and_keeps_the_login_under_the_data_root(workspace, google):
    client = write_client()

    result = workspace.run("google", "login").json()

    paths = load_paths()
    assert google.flows == [(str(client), google_login.SCOPES)]
    assert result["account"] == "creator@example.com"
    assert result["signed_in_at"] == SIGNED_IN
    assert sorted(result["scopes"]) == sorted(google_login.SCOPES)
    assert result["login"] == str(paths.google_login)
    assert paths.google_login.parent == paths.data_root / "secrets"
    saved = json.loads(paths.google_login.read_text(encoding="utf-8"))
    assert saved["signed_in_at"] == SIGNED_IN
    assert saved["account"] == "creator@example.com"
    assert saved["credentials"]["refresh_token"] == "refresh-1"


def test_the_login_asks_only_for_drive_files_drive_reading_and_sending_mail():
    assert google_login.SCOPES == (
        "https://www.googleapis.com/auth/drive.file",
        "https://www.googleapis.com/auth/drive.readonly",
        "https://www.googleapis.com/auth/gmail.send",
    )


def test_login_without_the_client_file_points_to_the_setup_wizard(workspace, google):
    result = workspace.run("google", "login")

    assert result.exit_code == 1
    assert "scripts/setup-google.sh" in result.err
    assert str(load_paths().google_client) in result.err
    assert google.flows == []
    assert not load_paths().google_login.exists()


def test_login_refuses_a_client_that_is_not_a_desktop_client(workspace, google):
    write_client({"web": DESKTOP_CLIENT["installed"]})

    result = workspace.run("google", "login")

    assert result.exit_code == 1
    assert "Desktop app" in result.err
    assert google.flows == []


def test_login_refuses_a_client_file_that_is_not_json(workspace, google):
    path = load_paths().google_client
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not json", encoding="utf-8")

    result = workspace.run("google", "login")

    assert result.exit_code == 1
    assert "client file" in result.err
    assert google.flows == []


def test_login_refuses_when_a_permission_was_left_unticked_and_writes_nothing(workspace, google):
    write_client()
    google.granted = [scope for scope in google_login.SCOPES if not scope.endswith("gmail.send")]

    result = workspace.run("google", "login")

    assert result.exit_code == 1
    assert "gmail.send" in result.err
    assert "tick every box" in result.err
    assert not load_paths().google_login.exists()


def test_login_writes_nothing_when_google_refuses_the_first_request(workspace, google):
    write_client()
    google.problem = "The Drive API isn't enabled"

    result = workspace.run("google", "login")

    assert result.exit_code == 1
    assert "Drive API" in result.err
    assert not load_paths().google_login.exists()


def test_check_says_the_login_works_but_the_seven_day_check_is_not_due_yet(workspace, google, monkeypatch):
    write_client()
    workspace.run("google", "login").json()
    monkeypatch.setattr("media_pipeline.google_login.now", at("2026-12-04T10:00:00-06:00"))

    result = workspace.run("google", "check").json()

    assert result["account"] == "creator@example.com"
    assert result["login_works"] is True
    assert result["days_since_sign_in"] == 2
    assert result["seven_day_check"] == "not yet: run `google check` again after 2026-12-09 09:00"


def test_check_passes_the_seven_day_check_once_a_week_has_gone_by(workspace, google, monkeypatch):
    write_client()
    workspace.run("google", "login").json()
    monkeypatch.setattr("media_pipeline.google_login.now", at("2026-12-10T08:00:00-06:00"))

    result = workspace.run("google", "check").json()

    assert result["days_since_sign_in"] == 7
    assert result["seven_day_check"] == "passed"


def test_check_without_a_login_says_to_sign_in_first(workspace, google):
    result = workspace.run("google", "check")

    assert result.exit_code == 1
    assert "google login" in result.err


def test_check_reports_a_failed_refresh_and_keeps_the_saved_login(workspace, google):
    write_client()
    workspace.run("google", "login").json()
    before = load_paths().google_login.read_text(encoding="utf-8")
    google.problem = "The Google login has expired or was revoked"

    result = workspace.run("google", "check")

    assert result.exit_code == 1
    assert "expired or was revoked" in result.err
    assert load_paths().google_login.read_text(encoding="utf-8") == before


def test_check_keeps_a_refresh_token_google_replaced(workspace, google):
    write_client()
    workspace.run("google", "login").json()
    google.refresh_token = "refresh-2"

    workspace.run("google", "check").json()

    saved = json.loads(load_paths().google_login.read_text(encoding="utf-8"))
    assert saved["credentials"]["refresh_token"] == "refresh-2"
    assert saved["signed_in_at"] == SIGNED_IN


def test_an_expired_or_revoked_refresh_says_to_sign_in_again():
    message = google_login.refresh_problem("invalid_grant: Token has been expired or revoked.")

    assert "expired or was revoked" in message
    assert "google login" in message


def test_other_refresh_failures_are_passed_on():
    assert "temporarily_unavailable" in google_login.refresh_problem("temporarily_unavailable: try later")


def test_a_disabled_drive_api_points_to_the_wizard_stage_that_enables_it():
    body = json.dumps(
        {"error": {"code": 403, "message": "Google Drive API has not been used in project 123 before or it is disabled.",
                   "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "SERVICE_DISABLED"}]}}
    )

    message = google_login.drive_problem(403, body)

    assert "Drive API isn't enabled" in message
    assert "stage 3" in message


def test_other_drive_errors_give_the_status_and_googles_message():
    body = json.dumps({"error": {"code": 500, "message": "Backend Error"}})

    message = google_login.drive_problem(500, body)

    assert "500" in message
    assert "Backend Error" in message
