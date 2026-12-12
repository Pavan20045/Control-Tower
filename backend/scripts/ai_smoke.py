import sys
import time

from app.ai.provider import extract_json_object, get_ai_provider
from app.core.auth import Role, User
from app.core.config import settings
from app.core.database import SessionLocal
from app.services.ai_proposals import create_proposal

SMOKE_NOTE = (
    "Vendor confirmed R-102 slips by 5 days. "
    "Can we move order O-5002 to BOM? Customer wants partial."
)


def main() -> None:
    if settings.ai_provider.lower() == "mock":
        print("Refusing to run ai_smoke when AI_PROVIDER=mock")
        sys.exit(1)

    provider = get_ai_provider()
    t0 = time.perf_counter()
    try:
        raw = provider.complete(
            "Return JSON only.",
            'Return {"ok": true} and nothing else.',
        )
        parsed = extract_json_object(raw)
        trivial_ms = int((time.perf_counter() - t0) * 1000)
        print(
            f"trivial_call: provider={settings.ai_provider} model={settings.ai_model} "
            f"latency_ms={trivial_ms} ok={parsed.get('ok')}"
        )
    except Exception as exc:
        trivial_ms = int((time.perf_counter() - t0) * 1000)
        print(
            f"trivial_call_failed: provider={settings.ai_provider} model={settings.ai_model} "
            f"latency_ms={trivial_ms} error={exc}"
        )
        sys.exit(1)

    user = User(username="ai-smoke", role=Role.PLANNER)
    t1 = time.perf_counter()
    with SessionLocal() as db:
        try:
            proposal = create_proposal(db, SMOKE_NOTE, user)
            latency_ms = int((time.perf_counter() - t1) * 1000)
            action_types = [a.get("type") for a in (proposal.actions or [])]
            applicable = [a.get("applicable") for a in (proposal.actions or [])]
            print(
                f"planner_note: provider={settings.ai_provider} model={settings.ai_model} "
                f"latency_ms={latency_ms} action_types={action_types} "
                f"applicable={applicable} error=None"
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t1) * 1000)
            print(
                f"planner_note_failed: provider={settings.ai_provider} model={settings.ai_model} "
                f"latency_ms={latency_ms} error={exc}"
            )
            sys.exit(1)
        finally:
            db.rollback()


if __name__ == "__main__":
    main()
