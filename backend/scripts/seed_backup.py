"""Verify a local demo database and protect populated databases before CLI reseeding."""

import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkstemp

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.database import Base

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_RESERVED_DATABASES = {
    "mysql",
    "information_schema",
    "performance_schema",
    "sys",
    "postgres",
    "template0",
    "template1",
}
_TARGET_OVERRIDES = {
    "host",
    "hostaddr",
    "port",
    "dbname",
    "database",
    "user",
    "unix_socket",
    "service",
    "read_default_file",
    "read_default_group",
}


def require_local_seed_target(engine: Engine) -> str:
    """Reject hosted systems and connection overrides before opening a connection."""
    url = engine.url
    name = url.database
    if settings.render or settings.environment != "development":
        raise RuntimeError("Refusing to reseed outside local development")
    if (
        engine.dialect.name not in {"mysql", "postgresql"}
        or url.host not in _LOCAL_HOSTS
        or not name
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}", name)
        or name.lower() in _RESERVED_DATABASES
        or any(option.lower() in _TARGET_OVERRIDES for option in url.query)
    ):
        raise RuntimeError("Select a dedicated loopback MySQL or PostgreSQL demo database")
    return name


def verify_seed_target(engine: Engine, name: str) -> bool:
    """Verify database identity and migration readiness; return whether app data exists."""
    statement = (
        "SELECT DATABASE()" if engine.dialect.name == "mysql" else "SELECT current_database()"
    )
    try:
        with engine.connect() as conn:
            if conn.scalar(text(statement)) != name:
                raise RuntimeError("Connected database does not match the selected seed target")
            tables = set(inspect(conn).get_table_names())
            if "alembic_version" not in tables or not {"orders", "skus", "locations"} <= tables:
                raise RuntimeError("Run Alembic migrations before reseeding")
            quote = conn.dialect.identifier_preparer.quote
            for table in sorted(tables & set(Base.metadata.tables)):
                if conn.execute(text(f"SELECT 1 FROM {quote(table)} LIMIT 1")).first():
                    return True
    except SQLAlchemyError:
        raise RuntimeError("Could not verify the local seed database") from None
    return False


def _dump_command(engine: Engine, name: str) -> tuple[list[str], dict[str, str]]:
    url = engine.url
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PG", "MYSQL_"))}
    if engine.dialect.name == "mysql":
        tool = "mysqldump"
        args = [
            "--no-defaults",
            "--protocol=TCP",
            "--single-transaction",
            "--no-tablespaces",
            "--set-gtid-purged=OFF",
            "--host",
            url.host or "localhost",
            "--port",
            str(url.port or 3306),
            "--user",
            url.username or "",
            "--",
            name,
        ]
        env["MYSQL_PWD"] = url.password or ""
    else:
        tool = "pg_dump"
        args = [
            "--format=plain",
            "--no-owner",
            "--no-privileges",
            "--no-password",
            "--host",
            url.host or "localhost",
            "--port",
            str(url.port or 5432),
            "--username",
            url.username or "",
            "--dbname",
            name,
        ]
        env["PGPASSWORD"] = url.password or ""
    executable = shutil.which(tool)
    if not executable:
        raise RuntimeError(
            f"Install {tool} or put it on PATH before reseeding a populated database"
        )
    return [executable, *args], env


def write_seed_backup(engine: Engine, name: str, directory: Path) -> Path:
    """Save a private logical dump; a failed or empty dump never authorizes a reset."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    cmd, env = _dump_command(engine, name)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    fd, temp = mkstemp(prefix=f"{name}-{stamp}-", suffix=".partial", dir=directory)
    scratch = Path(temp)
    try:
        with os.fdopen(fd, "wb") as out:
            run = subprocess.run(
                cmd,
                env=env,
                stdout=out,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=180,
            )
            out.flush()
            os.fsync(out.fileno())
        if run.returncode or not scratch.stat().st_size:
            raise RuntimeError("Database backup failed or was empty; no reset was performed")
        path = scratch.with_suffix(".sql")
        scratch.replace(path)
        return path
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError(
            "Could not safely complete the database backup; no reset was performed"
        ) from None
    finally:
        scratch.unlink(missing_ok=True)
