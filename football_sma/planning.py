"""Planification symbolique (TP3).

- ``ActionSchema`` : action décrite par préconditions et effets (STRIPS minimal).
- ``bfs_plan`` : recherche en largeur dans l'espace des états.
- ``PlannedAction`` : action planifiée avec exécutant, cible et date au plus tôt.
- ``detect_conflicts`` / ``resolve_conflicts`` : coordination multi-agent.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from typing import Callable, FrozenSet, Iterable

# --------------------------------------------------------------- prédicats
HAS_BALL = "HAS_BALL"
BALL_DEFENSIVE = "BALL_DEFENSIVE"
BALL_MIDDLE = "BALL_MIDDLE"
BALL_ADVANCED = "BALL_ADVANCED"
MATE_FREE = "MATE_FREE"
SPACE_CREATED = "SPACE_CREATED"
SHOT_CREATED = "SHOT_CREATED"


@dataclass(frozen=True)
class ActionSchema:
    name: str
    preconditions: FrozenSet[str]
    add_effects: FrozenSet[str]
    del_effects: FrozenSet[str]


DRIBBLE_FORWARD = ActionSchema(
    "DRIBBLE_FORWARD",
    frozenset({HAS_BALL}),
    frozenset({BALL_ADVANCED}),
    frozenset({BALL_MIDDLE, BALL_DEFENSIVE}),
)

PASS_FORWARD = ActionSchema(
    "PASS_FORWARD",
    frozenset({HAS_BALL, MATE_FREE}),
    frozenset({BALL_ADVANCED}),
    frozenset({BALL_MIDDLE, BALL_DEFENSIVE}),
)

RUN_INTO_SPACE = ActionSchema(
    "RUN_INTO_SPACE",
    frozenset({HAS_BALL}),
    frozenset({SPACE_CREATED}),
    frozenset(),
)

SHOOT = ActionSchema(
    "SHOOT",
    frozenset({HAS_BALL, BALL_ADVANCED}),
    frozenset({SHOT_CREATED}),
    frozenset(),
)

# L'ordre compte pour le BFS (départage déterministe).
ACTIONS: tuple[ActionSchema, ...] = (
    DRIBBLE_FORWARD,
    PASS_FORWARD,
    RUN_INTO_SPACE,
    SHOOT,
)

ACTIONS_BY_NAME: dict[str, ActionSchema] = {action.name: action for action in ACTIONS}


def applicable(action: ActionSchema, state: FrozenSet[str]) -> bool:
    return action.preconditions <= state


def apply_action(action: ActionSchema, state: FrozenSet[str]) -> FrozenSet[str]:
    return frozenset((state - action.del_effects) | action.add_effects)


def bfs_plan(
    initial_state: FrozenSet[str],
    goal_test: Callable[[FrozenSet[str]], bool],
    actions: Iterable[ActionSchema] = ACTIONS,
    max_depth: int = 8,
) -> list[str] | None:
    """Recherche en largeur. Retourne une liste de noms d'actions ou None."""
    actions = tuple(actions)
    frontier: deque[tuple[FrozenSet[str], list[str]]] = deque([(initial_state, [])])
    visited: set[FrozenSet[str]] = {initial_state}

    while frontier:
        state, plan = frontier.popleft()
        if goal_test(state):
            return plan
        if len(plan) >= max_depth:
            continue
        for action in actions:
            if not applicable(action, state):
                continue
            next_state = apply_action(action, state)
            if next_state not in visited:
                visited.add(next_state)
                frontier.append((next_state, plan + [action.name]))
    return None


# --------------------------------------------------------------- buts (TP3)
GOAL_TESTS: dict[str, Callable[[FrozenSet[str]], bool]] = {
    "SCORE": lambda s: SHOT_CREATED in s,
    "PROGRESS": lambda s: BALL_ADVANCED in s,
    "KEEP_POSSESSION": lambda s: BALL_ADVANCED in s,
    "OFFER_SUPPORT": lambda s: SPACE_CREATED in s,
}


def plan_for_intention(
    intention: str,
    initial_state: FrozenSet[str],
    prefer_pass: bool = False,
    max_depth: int = 6,
) -> list[str]:
    """Plan symbolique associé à une intention BDI (liste vide = action directe)."""
    goal_test = GOAL_TESTS.get(intention)
    if goal_test is None:
        return []

    if prefer_pass:
        ordered = (PASS_FORWARD, DRIBBLE_FORWARD, RUN_INTO_SPACE, SHOOT)
    else:
        ordered = ACTIONS

    plan = bfs_plan(initial_state, goal_test, ordered, max_depth=max_depth)
    return plan or []


# ----------------------------------------------------- planification multi-agent
@dataclass(frozen=True)
class PlannedAction:
    actor_id: int
    name: str
    target_id: int | None = None
    earliest_tick: int = 0
    zone: str | None = None


@dataclass(frozen=True)
class Conflict:
    first: PlannedAction
    second: PlannedAction
    reason: str


def detect_conflicts(actions: Iterable[PlannedAction]) -> list[Conflict]:
    """Détecte les conflits temporels, de cible et de zone."""
    actions = list(actions)
    conflicts: list[Conflict] = []
    for i, first in enumerate(actions):
        for second in actions[i + 1 :]:
            if first.earliest_tick != second.earliest_tick:
                continue
            if first.actor_id == second.actor_id and first.name != second.name:
                conflicts.append(Conflict(first, second, "same_actor"))
            elif (
                first.target_id is not None
                and first.target_id == second.target_id
                and first.actor_id != second.actor_id
            ):
                conflicts.append(Conflict(first, second, "same_target"))
            elif (
                first.zone is not None
                and first.zone == second.zone
                and first.actor_id != second.actor_id
            ):
                conflicts.append(Conflict(first, second, "same_zone"))
    return conflicts


def resolve_conflicts(
    actions: Iterable[PlannedAction],
    shift: int = 1,
) -> list[PlannedAction]:
    """Résout les conflits en décalant l'action la plus tardive.

    Version pédagogique : on ordonnance au lieu de réallouer.  L'appelant peut
    ensuite décider de réallouer une tâche si le décalage est trop important.
    """
    ordered = sorted(actions, key=lambda a: (a.earliest_tick, a.actor_id, a.name))
    resolved: list[PlannedAction] = []
    for action in ordered:
        candidate = action
        while any(
            _conflict_between(candidate, other) for other in resolved
        ):
            candidate = replace(candidate, earliest_tick=candidate.earliest_tick + shift)
        resolved.append(candidate)
    return resolved


def _conflict_between(first: PlannedAction, second: PlannedAction) -> bool:
    return bool(detect_conflicts([first, second]))
