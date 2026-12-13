from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core import auth, reviewer_sessions
from app.core.config import Settings
from app.main import create_app
from app.models.reviewer_session import ReviewerSession

ROLES = ("planner", "support", "supervisor")
ME = "/api/v1/me"
SESSION = "/api/v1/reviewer-session"


def _fixture(
    monkeypatch: pytest.MonkeyPatch, hosted: bool
) -> tuple[Settings, str, str, dict[str, str]]:
    ui = "https://frontend.example" if hosted else "http://localhost:5173"
    api = "https://backend.example" if hosted else "http://localhost:8000"
    tokens = {role: f"test-fixture-{role}-" + "x" * 32 for role in ROLES}
    config = Settings.model_validate(
        {
            "environment": "production" if hosted else "test",
            "render": hosted,
            "public_demo_read_only": True,
            "cors_origins": [ui],
            **{f"demo_{role}_token": value for role, value in tokens.items()},
        }
    )
    monkeypatch.setattr(auth, "settings", config)
    return config, ui, api, tokens


def _login(client: TestClient, token: str, ui: str, role: str) -> str:
    response = client.post(
        SESSION, params={"role": role}, headers={"Origin": ui, "Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"role": role}
    return str(response.headers["set-cookie"]).split(";", maxsplit=1)[0]


def _role_on_worker(app: FastAPI, api: str, cookie: str) -> str:
    with TestClient(app, base_url=api) as client:
        response = client.get(ME, headers={"Cookie": cookie})
        assert response.status_code == 200, response.text
        return str(response.json()["role"])


@pytest.mark.parametrize("hosted", [False, True])
@pytest.mark.parametrize("role", ROLES)
def test_reviewer_cookie_survives_worker_replacement_and_revokes_everywhere(
    monkeypatch: pytest.MonkeyPatch, db_session: Session, hosted: bool, role: str
) -> None:
    config, ui, api, tokens = _fixture(monkeypatch, hosted)
    factory = sessionmaker(bind=db_session.get_bind())
    with TestClient(create_app(config, reviewer_session_factory=factory), base_url=api) as original:
        cookie = _login(original, tokens[role], ui, role)
    digest = sha256(cookie.split("=", maxsplit=1)[1].encode()).hexdigest()
    assert db_session.scalar(select(ReviewerSession.token_digest)) == digest

    first_app = create_app(config, reviewer_session_factory=factory)
    second_app = create_app(config, reviewer_session_factory=factory)
    with ThreadPoolExecutor(max_workers=2) as pool:
        checks = [
            pool.submit(_role_on_worker, worker, api, cookie) for worker in (first_app, second_app)
        ]
        assert [future.result(timeout=10) for future in checks] == [role, role]
    target = "support" if role != "support" else "planner"
    with TestClient(first_app, base_url=api, headers={"Cookie": cookie}) as switching:
        new_cookie = _login(switching, tokens[target], ui, target)
    assert new_cookie != cookie
    with TestClient(second_app, base_url=api) as second:
        assert second.get(ME, headers={"Cookie": cookie}).status_code == 401
        assert second.get(ME, headers={"Cookie": new_cookie}).json() == {"role": target}
        assert (
            second.delete(SESSION, headers={"Origin": ui, "Cookie": new_cookie}).status_code == 204
        )
    with TestClient(first_app, base_url=api) as first:
        assert first.get(ME, headers={"Cookie": new_cookie}).status_code == 401


def test_database_outage_does_not_revoke_or_clear_session(
    monkeypatch: pytest.MonkeyPatch, reviewer_session_factory: sessionmaker[Session]
) -> None:
    config, ui, api, tokens = _fixture(monkeypatch, True)
    with TestClient(
        create_app(config, reviewer_session_factory=reviewer_session_factory), base_url=api
    ) as client:
        _login(client, tokens["planner"], ui, "planner")

        def unavailable(*_args: object) -> str:
            raise OperationalError(None, None, Exception("isolated session DB unavailable"))

        with monkeypatch.context() as failure:
            failure.setattr(reviewer_sessions, "active_role", unavailable)
            response = client.get(ME)
            assert response.status_code == 503
            assert response.headers["Cache-Control"] == "no-store"
            assert "Set-Cookie" not in response.headers
        assert client.get(ME).json() == {"role": "planner"}
