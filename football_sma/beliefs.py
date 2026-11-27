"""Croyances et révision (TP2).

Chaque croyance porte sa valeur, sa source, le tick où elle a été acquise et un
niveau de confiance.  La politique de révision est volontairement simple mais
fidèle à l'esprit des TMS/ATMS présentés en cours :

1. une information plus fiable remplace l'ancienne ;
2. à confiance égale, l'information la plus récente gagne ;
3. une information moins fiable est ignorée.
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

    def __repr__(self) -> str:  # pragma: no cover - confort de debug
        return f"Belief({self.value!r}, {self.source}, t={self.tick}, c={self.confidence})"


class BeliefBase:
    """Base de croyances avec révision source / confiance / récence."""

    def __init__(self) -> None:
        self.data: dict[str, Belief] = {}
        self.revision_count = 0

    # ------------------------------------------------------------------ accès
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

    # --------------------------------------------------------------- révision
    def revise(
        self,
        key: str,
        value: Any,
        source: str,
        tick: int,
        confidence: float = 1.0,
    ) -> bool:
        """Révise une croyance. Retourne True si la valeur a effectivement changé."""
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
            # Même valeur : on rafraîchit seulement les métadonnées.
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
        """Applique plusieurs révisions, retourne le nombre de changements."""
        changes = 0
        for key, value, source, tick, confidence in updates:
            if self.revise(key, value, source, tick, confidence):
                changes += 1
        return changes

    # ---------------------------------------------------------------- export
    def compact(self) -> dict[str, Any]:
        """Vue sérialisable pour le journal d'explicabilité."""
        return {key: belief.value for key, belief in self.data.items()}

    def sources(self) -> dict[str, str]:
        return {key: belief.source for key, belief in self.data.items()}

    def clear(self) -> None:
        self.data.clear()
        self.revision_count = 0
