import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.errors import register_error_handlers


class _FakeOrigError(Exception):
    def __init__(self, errno: int, msg: str) -> None:
        super().__init__(errno, msg)
        self.args = (errno, msg)


class _FakePostgresError(Exception):
    def __init__(self, sqlstate: str) -> None:
        super().__init__("postgres integrity error")
        self.sqlstate = sqlstate


def _make_app_with_orig(orig: Exception) -> FastAPI:
    test_app = FastAPI()
    register_error_handlers(test_app)

    @test_app.get("/trigger")
    def trigger() -> None:
        raise IntegrityError("stmt", {}, orig)

    return test_app


def test_integrity_error_1062_returns_409() -> None:
    client = TestClient(
        _make_app_with_orig(_FakeOrigError(1062, "db error")), raise_server_exceptions=False
    )
    res = client.get("/trigger")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "CONFLICT"


def test_integrity_error_1452_returns_422() -> None:
    client = TestClient(
        _make_app_with_orig(_FakeOrigError(1452, "db error")), raise_server_exceptions=False
    )
    res = client.get("/trigger")
    assert res.status_code == 422
    assert "Invalid reference" in res.json()["error"]["message"]


def test_integrity_error_other_returns_500() -> None:
    client = TestClient(
        _make_app_with_orig(_FakeOrigError(9999, "db error")), raise_server_exceptions=False
    )
    res = client.get("/trigger")
    assert res.status_code == 500
    assert res.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"


@pytest.mark.parametrize(
    ("sqlstate", "status_code", "code"),
    [
        ("23505", 409, "CONFLICT"),
        ("23503", 422, "UNPROCESSABLE_ENTITY"),
        ("23514", 500, "INTERNAL_SERVER_ERROR"),
    ],
)
def test_postgres_integrity_errors(sqlstate: str, status_code: int, code: str) -> None:
    client = TestClient(
        _make_app_with_orig(_FakePostgresError(sqlstate)), raise_server_exceptions=False
    )
    res = client.get("/trigger")
    assert res.status_code == status_code
    assert res.json()["error"]["code"] == code
