"""Thread-safe in-process cooldowns for the configured provider and credentials."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from threading import Lock
from time import monotonic
from typing import Literal

CredentialLabel = Literal["primary", "secondary"]
_TRANSIENT_COOLDOWN = 10.0
_AUTH_COOLDOWN = 60.0
_DEFAULT_QUOTA_COOLDOWN = 60.0


@dataclass
class _Slot:
    until: float = 0.0
    probing: bool = False
    version: int = 0

    def take(self, now: float) -> bool:
        if self.probing or now < self.until:
            return False
        self.probing = self.until > 0
        return True


@dataclass(frozen=True)
class Lease:
    label: CredentialLabel
    key_probe: bool
    scope_probe: bool
    key_version: int
    scope_version: int


class CredentialHealth:
    """Keep each key independent except when a provider explicitly throttles the scope."""

    def __init__(self) -> None:
        self._slots = {"primary": _Slot(), "secondary": _Slot()}
        self._scope = _Slot()
        self._throttled_label: CredentialLabel | None = None
        self._lock = Lock()

    def take(self, labels: tuple[CredentialLabel, ...]) -> Lease | None:
        """Give a recovered primary or provider scope only one concurrent probe."""
        with self._lock:
            now = monotonic()
            if self._scope.probing or now < self._scope.until:
                return None
            for label in labels:
                if self._throttled_label is not None and label != self._throttled_label:
                    continue
                slot = self._slots[label]
                if slot.take(now):
                    self._scope.probing = self._scope.until > 0
                    return Lease(
                        label, slot.probing, self._scope.probing, slot.version, self._scope.version
                    )
            return None

    def can_continue(self, lease: Lease) -> bool:
        """Do not retry an in-flight call after another request imposes a shared cooldown."""
        with self._lock:
            return lease.scope_probe or self._throttled_label is None

    def succeeded(self, lease: Lease) -> None:
        with self._lock:
            slot = self._slots[lease.label]
            if lease.key_probe:
                if lease.key_version == slot.version:
                    slot.until = 0.0
                slot.probing = False
            if lease.scope_probe:
                self._scope.probing = False
                if lease.scope_version == self._scope.version:
                    self._scope = _Slot()
                    self._throttled_label = None

    def failed(
        self,
        lease: Lease,
        *,
        shared: bool = False,
        retry_after: float | None = None,
        credential_rejected: bool = False,
        transient: bool = False,
    ) -> None:
        with self._lock:
            now = monotonic()
            slot = self._slots[lease.label]
            if lease.key_probe:
                slot.probing = False
            delay = _AUTH_COOLDOWN if credential_rejected else _TRANSIENT_COOLDOWN
            if credential_rejected or transient:
                slot.until = max(slot.until, now + delay)
                slot.version += 1
            if shared or lease.scope_probe:
                pause = _DEFAULT_QUOTA_COOLDOWN if retry_after is None else max(1.0, retry_after)
                self._scope.until = max(self._scope.until, now + pause)
                self._scope.version += 1
                if lease.scope_probe:
                    self._scope.probing = False
                # Only the original credential can prove recovery; do not change keys on a 429.
                self._throttled_label = self._throttled_label or lease.label


_registry_lock = Lock()


@lru_cache(maxsize=16)
def _health(scope: str, primary: bytes, secondary: bytes) -> CredentialHealth:
    return CredentialHealth()


def shared_health(scope: str, primary: str, secondary: str | None) -> CredentialHealth:
    """Share state between fresh request providers without keeping secrets in cache keys."""
    with _registry_lock:
        return _health(
            scope, sha256(primary.encode()).digest(), sha256((secondary or "").encode()).digest()
        )
