from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.errors import register_error_handlers


class _FakeOrigError(Exception):
    def __init__(self, errno: int, msg: str) -> None:
        super().__init__(errno, msg)
        self.args = (errno, msg)


def _make_app_with_errno(errno: int) -> FastAPI:
    test_app = FastAPI()
    register_error_handlers(test_app)

    @test_app.get("/trigger")
    def trigger() -> None:
        raise IntegrityError("stmt", {}, _FakeOrigError(errno, "db error"))

    return test_app


def test_integrity_error_1062_returns_409() -> None:
    client = TestClient(_make_app_with_errno(1062), raise_server_exceptions=False)
    res = client.get("/trigger")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "CONFLICT"


def test_integrity_error_1452_returns_422() -> None:
    client = TestClient(_make_app_with_errno(1452), raise_server_exceptions=False)
    res = client.get("/trigger")
    assert res.status_code == 422
    assert "Invalid reference" in res.json()["error"]["message"]


def test_integrity_error_other_returns_500() -> None:
    client = TestClient(_make_app_with_errno(9999), raise_server_exceptions=False)
    res = client.get("/trigger")
    assert res.status_code == 500
    assert res.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
