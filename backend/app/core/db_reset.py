"""Reset application tables for seed and isolated test fixtures only."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.core.database import Base


def reset_application_tables(engine: Engine) -> None:
    """Empty application tables and reset identifiers; leave migrations intact."""
    with engine.begin() as conn:
        inspector = inspect(conn)
        preparer = conn.dialect.identifier_preparer
        names = sorted(set(inspector.get_table_names()) & set(Base.metadata.tables))
        if not names:
            return

        if conn.dialect.name == "postgresql":
            schema = inspector.default_schema_name
            if schema is None:
                raise RuntimeError("Could not determine the PostgreSQL reset schema")
            qualified = ", ".join(
                f"{preparer.quote_schema(schema)}.{preparer.quote(name)}" for name in names
            )
            # No CASCADE: fail safely if an unrelated table references an app table.
            conn.execute(text(f"TRUNCATE TABLE {qualified} RESTART IDENTITY"))
        elif conn.dialect.name == "mysql":
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            try:
                for name in names:
                    conn.execute(text(f"TRUNCATE TABLE {preparer.quote(name)}"))
            finally:
                conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        else:
            raise ValueError(f"Unsupported database dialect: {conn.dialect.name}")
