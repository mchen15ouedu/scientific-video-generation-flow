"""The pipeline's sign-in to the creator's own Google account (ticket 05).

The OAuth client is a Desktop app created in Google's Personal mode, so only the
creator's account can sign in, with no unverified-app screen and no 7-day login
expiry. The client file and the login live under `<data>/secrets`, outside the
repo and OneDrive; `scripts/setup-google.sh` walks the creator through making
them. YouTube gets its own sign-in once the channel exists (ticket 15).

Google is reached through two doors, faked in tests: `_run_flow` (the browser
sign-in) and `_whoami` (refresh the login, then ask Drive whose it is).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from media_pipeline.clock import now
from media_pipeline.errors import PipelineError
from media_pipeline.files import write_text_atomic
from media_pipeline.paths import Paths

__all__ = ["PipelineError", "SCOPES", "check", "drive_problem", "login", "refresh_problem"]

SCOPES = (
    "https://www.googleapis.com/auth/drive.file",  # create and edit the Docs and folders the pipeline makes
    "https://www.googleapis.com/auth/drive.readonly",  # fetch the recordings the creator puts in the Narration Drop
    "https://www.googleapis.com/auth/gmail.send",  # the ready-for-approval alert, sent to the creator only
)
SEVEN_DAYS = timedelta(days=7)
WIZARD = "scripts/setup-google.sh"
DRIVE_ABOUT = "https://www.googleapis.com/drive/v3/about"
SIGN_IN_AGAIN = "Run `python -m media_pipeline google login` again."


def login(paths: Paths) -> dict:
    """Sign in through the browser, check the login reaches Drive, and save it. Writes nothing on failure."""
    client = _read_client(paths.google_client)
    credentials = _run_flow(client, SCOPES)
    missing = [scope for scope in SCOPES if scope not in credentials.get("scopes", [])]
    if missing:
        raise PipelineError(
            "Google sign-in left out: " + ", ".join(missing) + ". Run `google login` again and tick every box "
            "on the consent screen. Nothing written."
        )
    credentials, account = _whoami(credentials)
    signed_in_at = now()
    record = {"signed_in_at": signed_in_at, "account": account, "scopes": list(SCOPES), "credentials": credentials}
    write_text_atomic(paths.google_login, json.dumps(record, indent=2) + "\n")
    return {"account": account, "signed_in_at": signed_in_at, "scopes": list(SCOPES), "login": str(paths.google_login)}


def check(paths: Paths) -> dict:
    """Refresh the saved login and ask Drive whose it is; report how long it has lasted (the 7-day check)."""
    record = _read_login(paths.google_login)
    credentials, account = _whoami(record["credentials"])
    if credentials.get("refresh_token") != record["credentials"].get("refresh_token"):
        write_text_atomic(paths.google_login, json.dumps({**record, "credentials": credentials}, indent=2) + "\n")
    signed_in = datetime.fromisoformat(record["signed_in_at"])
    lasted = datetime.fromisoformat(now()) - signed_in
    due = signed_in + SEVEN_DAYS
    return {
        "account": account,
        "login_works": True,
        "signed_in_at": record["signed_in_at"],
        "days_since_sign_in": lasted.days,
        "seven_day_check": "passed"
        if lasted > SEVEN_DAYS
        else f"not yet: run `google check` again after {due:%Y-%m-%d %H:%M}",
    }


def refresh_problem(error: str) -> str:
    """What to tell the creator when Google refuses to refresh the login."""
    if "invalid_grant" in error:
        return f"The Google login has expired or was revoked ({error}). {SIGN_IN_AGAIN}"
    return f"Google refused to refresh the login: {error}"


def drive_problem(status: int, body: str) -> str:
    """What to tell the creator when Drive refuses the "who am I" request."""
    try:
        error = json.loads(body).get("error", {})
    except (ValueError, AttributeError):
        error = {}
    reasons = {detail.get("reason") for detail in error.get("details", []) if isinstance(detail, dict)}
    if "SERVICE_DISABLED" in reasons or "accessNotConfigured" in body:
        return f"The Drive API isn't enabled in the Google Cloud project; enable it (stage 3 of {WIZARD})."
    return f"Drive answered {status}: {error.get('message') or body[:200]}"


def _read_client(path: Path) -> Path:
    if not path.exists():
        raise PipelineError(f"No Google OAuth client file at {path}. Run {WIZARD} to create and save it.")
    try:
        client = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise PipelineError(f"Cannot read the Google OAuth client file {path}: {error}") from error
    if not isinstance(client, dict) or "installed" not in client:
        raise PipelineError(
            f"{path} is not a Desktop app OAuth client. Create one with application type Desktop app "
            f"(stage 1 of {WIZARD})."
        )
    return path


def _read_login(path: Path) -> dict:
    if not path.exists():
        raise PipelineError(f"No Google login at {path}. Run `python -m media_pipeline google login` first.")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        record["credentials"], record["signed_in_at"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise PipelineError(f"Cannot read the Google login {path} ({error}). {SIGN_IN_AGAIN}") from error
    return record


def _run_flow(client: Path, scopes: tuple[str, ...]) -> dict:  # pragma: no cover - opens a browser
    """Open the browser at Google's sign-in, wait on localhost for the answer, return the login."""
    _trust_windows_certificates()
    os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"  # report unticked boxes ourselves instead of crashing
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(client), list(scopes))
    credentials = flow.run_local_server(
        port=0,
        prompt="consent",  # always return a refresh token, even after an earlier sign-in
        authorization_prompt_message="Opening Google sign-in in your browser:\n{url}",
        success_message="Signed in. You can close this tab and go back to the terminal.",
        timeout_seconds=600,
    )
    info = json.loads(credentials.to_json())
    granted = credentials.granted_scopes or credentials.scopes or []
    info["scopes"] = sorted(granted.split() if isinstance(granted, str) else granted)
    return info


def _whoami(credentials: dict) -> tuple[dict, str]:  # pragma: no cover - reaches Google
    """Refresh the login and ask Drive whose it is. Returns the refreshed login and the account's address."""
    _trust_windows_certificates()
    from google.auth.exceptions import RefreshError, TransportError
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_info(credentials, credentials.get("scopes"))
    try:
        creds.refresh(Request())
        response = AuthorizedSession(creds).get(DRIVE_ABOUT, params={"fields": "user(emailAddress)"}, timeout=30)
    except RefreshError as error:
        raise PipelineError(refresh_problem(str(error))) from error
    except TransportError as error:
        raise PipelineError(f"Couldn't reach Google: {error}") from error
    if response.status_code != 200:
        raise PipelineError(drive_problem(response.status_code, response.text))
    refreshed = json.loads(creds.to_json())
    refreshed["scopes"] = credentials.get("scopes", list(SCOPES))
    return refreshed, response.json()["user"]["emailAddress"]


def _trust_windows_certificates() -> None:  # pragma: no cover
    """The OU network needs the Windows certificate store (the same fix the Narration stage uses)."""
    try:
        import truststore
    except ImportError:
        return
    truststore.inject_into_ssl()
