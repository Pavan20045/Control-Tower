from itertools import permutations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core import auth, reviewer_attempts
from app.core.config import Settings
from app.main import create_app

ROLES = ("supervisor", "planner", "support")
SESSION = "/api/v1/reviewer-session"
ME = "/api/v1/me"


def _credential(role: str, hosted: bool) -> str:
    return ("fixture-" + "q" * 32 if hosted else "fixture-") + role


def _client(
    monkeypatch: pytest.MonkeyPatch, hosted: bool, reviewer_session_factory: sessionmaker[Session]
) -> tuple[TestClient, str]:
    origin = "https://ui.example" if hosted else "http://localhost:5173"
    config = Settings.model_validate(
        {
            "environment": "production" if hosted else "development",
            "render": hosted,
            "public_demo_read_only": True,
            "cors_origins": [origin],
            **{f"demo_{role}_token": _credential(role, hosted) for role in ROLES},
        }
    )
    monkeypatch.setattr(auth, "settings", config)
    return TestClient(
        create_app(config, reviewer_session_factory=reviewer_session_factory), base_url=origin
    ), origin


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize(("previous", "target"), list(permutations(ROLES, 2)))
def test_role_switch_rotates_session_and_rejects_incorrect_role(
    monkeypatch: pytest.MonkeyPatch,
    hosted: bool,
    previous: str,
    target: str,
    reviewer_session_factory: sessionmaker[Session],
) -> None:
    client, origin = _client(monkeypatch, hosted, reviewer_session_factory)
    assert client.get(ME).json() == {"role": "guest"}
    current_credential = f"Bearer {_credential(previous, hosted)}"
    login = client.post(
        SESSION,
        params={"role": previous},
        headers={"Origin": origin, "Authorization": current_credential},
    )
    assert login.json() == {"role": previous}
    cookie = login.headers["Set-Cookie"].split(";", 1)[0]
    for credential in ("Bearer invalid", current_credential, "Bearer planner-token"):
        rejected = client.post(
            SESSION,
            params={"role": target},
            headers={"Origin": origin, "Authorization": credential},
        )
        assert rejected.status_code == 401
        assert "Set-Cookie" not in rejected.headers
        assert client.get(ME).json() == {"role": previous}

    switched = client.post(
        SESSION,
        params={"role": target},
        headers={"Origin": origin, "Authorization": f"Bearer {_credential(target, hosted)}"},
    )
    assert switched.json() == {"role": target}
    assert switched.headers["Set-Cookie"].split(";", 1)[0] != cookie
    assert client.get(ME).json() == {"role": target}
    assert client.get(ME, headers={"Cookie": cookie}).status_code == 401


def test_local_guest_is_opt_in_and_local_sessions_are_origin_checked(
    monkeypatch: pytest.MonkeyPatch,
    reviewer_session_factory: sessionmaker[Session],
) -> None:
    client, origin = _client(monkeypatch, False, reviewer_session_factory)
    assert client.get("/api/v1/suppliers").status_code == 401
    headers = {"Origin": "http://other.example", "Authorization": "Bearer fixture-planner"}
    assert client.post(SESSION, params={"role": "planner"}, headers=headers).status_code == 403
    headers["Origin"] = origin
    signed_in = client.post(SESSION, params={"role": "planner"}, headers=headers)
    assert signed_in.json() == {"role": "planner"}
    assert "HttpOnly" in signed_in.headers["Set-Cookie"]
    assert "SameSite=Lax" in signed_in.headers["Set-Cookie"]
    assert client.delete(SESSION).status_code == 403
    assert client.delete(SESSION, headers={"Origin": origin}).status_code == 204
    assert client.get(ME).json() == {"role": "guest"}


def test_reviewer_exchange_limits_attempts_without_revoking_current_session(
    monkeypatch: pytest.MonkeyPatch,
    reviewer_session_factory: sessionmaker[Session],
) -> None:
    now = 100.0
    monkeypatch.setattr(reviewer_attempts, "monotonic", lambda: now)
    client, origin = _client(monkeypatch, True, reviewer_session_factory)
    headers = {"Origin": origin, "Authorization": f"Bearer {_credential('planner', True)}"}
    assert client.post(SESSION, params={"role": "planner"}, headers=headers).status_code == 200

    incorrect = {"Origin": origin, "Authorization": "Bearer invalid"}
    for _ in range(reviewer_attempts.REVIEWER_ATTEMPTS_PER_MINUTE - 1):
        assert (
            client.post(SESSION, params={"role": "supervisor"}, headers=incorrect).status_code
            == 401
        )

    headers["Authorization"] = f"Bearer {_credential('supervisor', True)}"
    limited = client.post(SESSION, params={"role": "supervisor"}, headers=headers)
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "60"
    assert "Set-Cookie" not in limited.headers
    assert client.get(ME).json() == {"role": "planner"}

    now += 60.0
    switched = client.post(SESSION, params={"role": "supervisor"}, headers=headers)
    assert switched.status_code == 200
    assert client.get(ME).json() == {"role": "supervisor"}
