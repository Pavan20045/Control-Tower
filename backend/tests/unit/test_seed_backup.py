import shutil
import subprocess
from pathlib import Path
from typing import BinaryIO, NoReturn
from unittest.mock import MagicMock

import pytest
from sqlalchemy.engine import make_url

from app.core.config import settings
from scripts import seed, seed_backup


def _engine(url: str, dialect: str = "mysql") -> MagicMock:
    engine = MagicMock()
    engine.url = make_url(url)
    engine.dialect.name = dialect
    return engine


@pytest.mark.parametrize(
    "url",
    [
        "mysql+pymysql://root:fake@example.com/scp_demo",
        "mysql+pymysql://root:fake@127.0.0.1/mysql",
        "mysql+pymysql://root:fake@127.0.0.1/scp_demo?unix_socket=/tmp/other",
        "mysql+pymysql://root:fake@127.0.0.1/",
    ],
)
def test_rejects_unsafe_seed_targets(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "render", False)
    engine = _engine(url)
    with pytest.raises(RuntimeError, match="dedicated loopback"):
        seed_backup.require_local_seed_target(engine)
    engine.connect.assert_not_called()


def test_render_cannot_reseed_even_with_development_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "render", True)
    with pytest.raises(RuntimeError, match="local development"):
        seed_backup.require_local_seed_target(_engine("mysql+pymysql://root@localhost/scp_demo"))


def test_backup_keeps_secret_out_of_args_and_publishes_nonempty_dump(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: "/bin/test-mysqldump")

    def dump(
        cmd: list[str], *, env: dict[str, str], stdout: BinaryIO, **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        assert "fake-fixture" not in cmd
        assert env["MYSQL_PWD"] == "fake-fixture"
        assert cmd[-1] == "scp_demo"
        stdout.write(b"-- synthetic dump test\n")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", dump)
    backup = seed_backup.write_seed_backup(
        _engine("mysql+pymysql://root:fake-fixture@127.0.0.1/scp_demo"), "scp_demo", tmp_path
    )
    assert backup.suffix == ".sql"
    assert backup.read_bytes() == b"-- synthetic dump test\n"
    assert list(tmp_path.iterdir()) == [backup]


@pytest.mark.parametrize("exit_code", [0, 1])
def test_empty_or_failed_dump_never_becomes_a_backup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, exit_code: int
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: "/bin/test-pg-dump")
    monkeypatch.setattr(
        subprocess, "run", lambda cmd, **_: subprocess.CompletedProcess(cmd, exit_code)
    )
    with pytest.raises(RuntimeError, match="no reset"):
        seed_backup.write_seed_backup(
            _engine("postgresql+psycopg://user:fake@127.0.0.1/scp_demo", "postgresql"),
            "scp_demo",
            tmp_path,
        )
    assert list(tmp_path.iterdir()) == []


def test_cli_checks_confirmation_and_backup_before_any_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset = MagicMock()
    monkeypatch.setattr(seed, "seed_database", reset)
    monkeypatch.setattr(seed, "require_local_seed_target", lambda _: "scp_demo")
    monkeypatch.setattr(seed, "verify_seed_target", lambda *_: True)

    def unavailable(*_args: object) -> NoReturn:
        raise RuntimeError("Backup failed; no reset was performed")

    monkeypatch.setattr(seed, "write_seed_backup", unavailable)
    with pytest.raises(SystemExit) as missing:
        seed.main(["--with-history"])
    assert missing.value.code == 1
    with pytest.raises(SystemExit) as failed:
        seed.main(["--with-history", "--confirm-database", "scp_demo"])
    assert failed.value.code == 1
    reset.assert_not_called()
