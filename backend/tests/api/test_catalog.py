from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.main import app
from app.models.catalog import SkuLock

PLANNER_HEADERS = {"Authorization": "Bearer planner-token"}
SUPPORT_HEADERS = {"Authorization": "Bearer support-token"}


def test_sku_crud_validation_and_lock(client: TestClient, db_session: Session) -> None:
    # Missing Idempotency-Key -> 400
    res = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Widget A", "lead_time_days": 2},
        headers=PLANNER_HEADERS,
    )
    assert res.status_code == 400

    # Invalid payload -> 422
    bad = client.post(
        "/api/v1/skus",
        json={"sku_code": "", "name": "Widget A", "lead_time_days": -1},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "sku-bad-1"},
    )
    assert bad.status_code == 422

    # Create SKU -> 201
    headers = {**PLANNER_HEADERS, "Idempotency-Key": "sku-create-1"}
    res = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Widget A", "lead_time_days": 2},
        headers=headers,
    )
    assert res.status_code == 201
    sku = res.json()
    assert sku["sku_code"] == "SKU-001"
    assert sku["version"] == 1

    # SkuLock row exists in DB
    lock = db_session.scalar(select(SkuLock).where(SkuLock.sku_id == sku["id"]))
    assert lock is not None

    # Get existing -> 200, get missing -> 404
    assert client.get(f"/api/v1/skus/{sku['id']}", headers=PLANNER_HEADERS).status_code == 200
    assert client.get("/api/v1/skus/999999", headers=PLANNER_HEADERS).status_code == 404

    # List -> 200
    lst = client.get("/api/v1/skus", headers=PLANNER_HEADERS)
    assert lst.status_code == 200
    assert len(lst.json()) == 1

    # Replay same Idempotency-Key + same body -> 201 without duplicate
    replay = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Widget A", "lead_time_days": 2},
        headers=headers,
    )
    assert replay.status_code == 201
    assert replay.json() == sku
    assert len(client.get("/api/v1/skus", headers=PLANNER_HEADERS).json()) == 1

    # Reuse same Idempotency-Key + different body -> 422
    mismatch = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-002", "name": "Widget B"},
        headers=headers,
    )
    assert mismatch.status_code == 422

    # Duplicate sku_code -> 409
    dup = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Duplicate"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "sku-create-2"},
    )
    assert dup.status_code == 409

    # Update SKU -> 200, version increments
    upd = client.patch(
        f"/api/v1/skus/{sku['id']}",
        json={"name": "Widget A+", "version": 1},
        headers=PLANNER_HEADERS,
    )
    assert upd.status_code == 200
    assert upd.json()["version"] == 2
    assert upd.json()["name"] == "Widget A+"

    # Stale version -> 409
    stale = client.patch(
        f"/api/v1/skus/{sku['id']}",
        json={"name": "Stale", "version": 1},
        headers=PLANNER_HEADERS,
    )
    assert stale.status_code == 409


def test_location_crud_and_role_permissions(client: TestClient) -> None:
    # Support role cannot create -> 403
    res = client.post(
        "/api/v1/locations",
        json={"code": "NJ-WH", "name": "New Jersey", "timezone": "America/New_York"},
        headers={**SUPPORT_HEADERS, "Idempotency-Key": "loc-1"},
    )
    assert res.status_code == 403

    # Planner creates -> 201
    res = client.post(
        "/api/v1/locations",
        json={"code": "NJ-WH", "name": "New Jersey", "timezone": "America/New_York"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "loc-1"},
    )
    assert res.status_code == 201
    loc = res.json()
    assert loc["code"] == "NJ-WH"

    # Duplicate code -> 409
    dup = client.post(
        "/api/v1/locations",
        json={"code": "NJ-WH", "name": "Duplicate"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "loc-2"},
    )
    assert dup.status_code == 409

    # Get existing -> 200, missing -> 404
    assert client.get(f"/api/v1/locations/{loc['id']}", headers=SUPPORT_HEADERS).status_code == 200
    assert client.get("/api/v1/locations/999999", headers=SUPPORT_HEADERS).status_code == 404

    # Support can read -> 200, cannot PATCH -> 403
    lst = client.get("/api/v1/locations", headers=SUPPORT_HEADERS)
    assert lst.status_code == 200
    assert len(lst.json()) == 1
    assert (
        client.patch(
            f"/api/v1/locations/{loc['id']}",
            json={"name": "Blocked", "version": 1},
            headers=SUPPORT_HEADERS,
        ).status_code
        == 403
    )

    # Planner PATCH -> 200, stale -> 409
    upd = client.patch(
        f"/api/v1/locations/{loc['id']}",
        json={"name": "New Jersey Hub", "version": 1},
        headers=PLANNER_HEADERS,
    )
    assert upd.status_code == 200
    assert upd.json()["version"] == 2
    assert (
        client.patch(
            f"/api/v1/locations/{loc['id']}",
            json={"name": "Stale", "version": 1},
            headers=PLANNER_HEADERS,
        ).status_code
        == 409
    )


def test_parallel_sku_creation_and_idempotency(test_engine: Engine, db_session: Session) -> None:
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    try:

        def post_sku(idem_key: str, sku_code: str) -> int:
            with TestClient(app) as c:
                r = c.post(
                    "/api/v1/skus",
                    json={"sku_code": sku_code, "name": "Parallel SKU"},
                    headers={**PLANNER_HEADERS, "Idempotency-Key": idem_key},
                )
                return int(r.status_code)

        # 1. Two parallel requests creating the same sku_code -> one 201, one 409
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(post_sku, "par-key-1", "SKU-RACE")
            f2 = pool.submit(post_sku, "par-key-2", "SKU-RACE")
            statuses = sorted([f1.result(), f2.result()])
        assert statuses == [201, 409]

        # 2. Two parallel requests with the same Idempotency-Key -> only 1 SKU created
        with ThreadPoolExecutor(max_workers=2) as pool:
            f3 = pool.submit(post_sku, "same-idem-key", "SKU-IDEM-RACE")
            f4 = pool.submit(post_sku, "same-idem-key", "SKU-IDEM-RACE")
            idem_statuses = [f3.result(), f4.result()]
        # One creates (201), the other either replays (201) or hits unique key race (409)
        assert 201 in idem_statuses
        with TestClient(app) as c:
            skus = c.get("/api/v1/skus", headers=PLANNER_HEADERS).json()
        assert sum(1 for s in skus if s["sku_code"] == "SKU-IDEM-RACE") == 1
    finally:
        app.dependency_overrides.clear()


def test_identifier_case_preserves_duplicate_and_replay_behavior(client: TestClient) -> None:
    path = "/api/v1/skus"
    body = {"sku_code": "SKU-CASE", "name": "Case test"}
    first = client.post(path, json=body, headers={**PLANNER_HEADERS, "Idempotency-Key": "Case-Key"})
    assert first.status_code == 201
    replay = client.post(
        path, json=body, headers={**PLANNER_HEADERS, "Idempotency-Key": "case-key"}
    )
    assert replay.status_code == 201
    assert replay.json() == first.json()
    duplicate = client.post(
        path,
        json={**body, "sku_code": "sku-case"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "case-key-new"},
    )
    assert duplicate.status_code == 409
    assert len(client.get(path, headers=PLANNER_HEADERS).json()) == 1
