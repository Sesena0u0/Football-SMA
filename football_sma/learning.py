"""Q-learning tabulaire (TP5).

La fonction Q est un dictionnaire creux ``(état, action) -> valeur``.  L'état
est un tuple discret produit par ``PlayerAgent.rl_state``.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any, Iterable


class QLearner:
    def __init__(
        self,
        actions: Iterable[str],
        alpha: float = 0.2,
        gamma: float = 0.95,
        epsilon: float = 0.2,
        q: dict[tuple[Any, str], float] | None = None,
    ) -> None:
        self.actions: list[str] = list(actions)
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon
        self.q: defaultdict[tuple[Any, str], float] = defaultdict(float)
        if q:
            self.q.update(q)
        self.updates = 0

    # ---------------------------------------------------------------- choix
    def choose(self, state: Any, rng: random.Random | None = None) -> str:
        """Politique ε-gloutonne. ``rng`` assure la reproductibilité."""
        rng = rng or random
        if rng.random() < self.epsilon:
            return self.actions[rng.randrange(len(self.actions))]
        return self.greedy(state)

    def greedy(self, state: Any) -> str:
        # ``max`` conserve le premier maximum : ordre d'actions déterministe.
        return max(self.actions, key=lambda action: self.q[(state, action)])

    def choose_from(
        self,
        state: Any,
        candidates: list[str],
        rng: random.Random | None = None,
    ) -> str:
        """ε-glouton restreint aux actions réellement disponibles U(x)."""
        candidates = [action for action in candidates if action in self.actions]
        if not candidates:
            candidates = list(self.actions)
        rng = rng or random
        if rng.random() < self.epsilon:
            return candidates[rng.randrange(len(candidates))]
        return max(candidates, key=lambda action: self.q[(state, action)])

    def value(self, state: Any, action: str) -> float:
        return self.q[(state, action)]

    def best_value(self, state: Any) -> float:
        return max(self.q[(state, action)] for action in self.actions)

    def values(self, state: Any) -> dict[str, float]:
        return {action: self.q[(state, action)] for action in self.actions}

    # --------------------------------------------------------------- update
    def update(
        self,
        state: Any,
        action: str,
        reward: float,
        next_state: Any,
    ) -> float:
        old = self.q[(state, action)]
        target = reward + self.gamma * self.best_value(next_state)
        self.q[(state, action)] = old + self.alpha * (target - old)
        self.updates += 1
        return self.q[(state, action)]

    # ------------------------------------------------------------- ε et I/O
    def set_epsilon(self, epsilon: float) -> None:
        self.epsilon = max(0.0, min(1.0, float(epsilon)))

    def decay_epsilon(self, factor: float, minimum: float = 0.05) -> None:
        self.epsilon = max(minimum, self.epsilon * factor)

    def export(self) -> dict[tuple[Any, str], float]:
        return dict(self.q)

    def load(self, q: dict[tuple[Any, str], float]) -> None:
        self.q.clear()
        self.q.update(q)

    def action_counts(self) -> dict[str, int]:
        """Nombre d'entrées Q par action (utile pour les métriques)."""
        counts = {action: 0 for action in self.actions}
        for (_state, action), value in self.q.items():
            if value != 0.0 and action in counts:
                counts[action] += 1
        return counts
