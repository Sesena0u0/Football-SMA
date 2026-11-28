"""Beliefs and revision (WP2).

Each belief has its own value, its source, the tick where it was acquired and a
level of confidence.  The revision policy is deliberately simple but
faithful to the spirit of the TMS/ATMS presented in class:

1. More reliable information replaces the old information.
2. With equal confidence, the most recent information prevails;
3. Less reliable information is ignored.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass
class Belief:
    value: Any
    source: str
    tick: int
    confidence: float = 1.0

    def __repr__(self) -> str:  # pragma: no cover - debug comfort
        return f"Belief({self.value!r}, {self.source}, t={self.tick}, c={self.confidence})"


class BeliefBase:
    """Belief base with source/trust/recency review."""

    def __init__(self) -> None:
        self.data: dict[str, Belief] = {}
        self.revision_count = 0

    # ACCESS
    def get(self, key: str, default: Any = None) -> Any:
        belief = self.data.get(key)
        return default if belief is None else belief.value

    def belief(self, key: str) -> Belief | None:
        return self.data.get(key)

    def __contains__(self, key: str) -> bool:
        return key in self.data

    def __getitem__(self, key: str) -> Belief:
        return self.data[key]

    def items(self) -> Iterable[tuple[str, Belief]]:
        return self.data.items()

    # Revision
    def revise(
        self,
        key: str,
        value: Any,
        source: str,
        tick: int,
        confidence: float = 1.0,
    ) -> bool:
        """Revises a belief. Returns True if the value has actually changed."""
        old = self.data.get(key)
        accept = False

        if old is None:
            accept = True
        elif confidence > old.confidence:
            accept = True
        elif confidence == old.confidence and tick >= old.tick:
            accept = True

        if not accept:
            return False

        changed = old is None or old.value != value
        if old is not None and not changed:
            # Same value: only the metadata is updated.
            self.data[key] = Belief(value, source, tick, confidence)
            return False

        self.data[key] = Belief(value, source, tick, confidence)
        if changed:
            self.revision_count += 1
        return changed

    def revise_many(
        self,
        updates: Iterable[tuple[str, Any, str, int, float]],
    ) -> int:
        """Applies multiple revisions, returns the number of changes."""
        changes = 0
        for key, value, source, tick, confidence in updates:
            if self.revise(key, value, source, tick, confidence):
                changes += 1
        return changes

    # ---------------------------------------------------------------- export
    def compact(self) -> dict[str, Any]:
        """Serialisable view for the explainability log."""
        return {key: belief.value for key, belief in self.data.items()}

    def sources(self) -> dict[str, str]:
        return {key: belief.source for key, belief in self.data.items()}

    def clear(self) -> None:
        self.data.clear()
        self.revision_count = 0
