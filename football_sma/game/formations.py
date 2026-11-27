"""Formation templates for 5-a-side through 11-a-side."""

from __future__ import annotations

from dataclasses import dataclass

VALID_ROLES = ("GK", "DEF", "MID", "FWD")


@dataclass(frozen=True)
class Slot:
    role: str
    x: float
    y: float


def _line(role: str, count: int, x: float, spread: float = 0.62) -> list[Slot]:
    if count <= 0:
        return []
    if count == 1:
        return [Slot(role, x, 0.50)]
    top = 0.50 - spread / 2.0
    step = spread / (count - 1)
    return [Slot(role, x, top + step * index) for index in range(count)]


def _build(groups: list[tuple[str, int, float, float]]) -> list[Slot]:
    slots = [Slot("GK", 0.045, 0.50)]
    for role, count, x, spread in groups:
        slots.extend(_line(role, count, x, spread))
    return slots


FORMATIONS: dict[int, dict[str, list[Slot]]] = {
    5: {
        "2-2": _build([("DEF", 2, 0.24, 0.50), ("FWD", 2, 0.66, 0.46)]),
        "1-2-1": _build([("DEF", 1, 0.23, 0.0), ("MID", 2, 0.46, 0.46), ("FWD", 1, 0.68, 0.0)]),
        "2-1-1": _build([("DEF", 2, 0.24, 0.50), ("MID", 1, 0.47, 0.0), ("FWD", 1, 0.68, 0.0)]),
        "3-1": _build([("DEF", 3, 0.24, 0.58), ("FWD", 1, 0.68, 0.0)]),
        "1-1-2": _build([("DEF", 1, 0.23, 0.0), ("MID", 1, 0.45, 0.0), ("FWD", 2, 0.67, 0.42)]),
    },
    6: {
        "2-2-1": _build([("DEF", 2, 0.23, 0.50), ("MID", 2, 0.46, 0.48), ("FWD", 1, 0.69, 0.0)]),
        "1-3-1": _build([("DEF", 1, 0.22, 0.0), ("MID", 3, 0.47, 0.60), ("FWD", 1, 0.70, 0.0)]),
        "3-2": _build([("DEF", 3, 0.23, 0.56), ("FWD", 2, 0.67, 0.42)]),
        "2-3": _build([("DEF", 2, 0.23, 0.48), ("FWD", 3, 0.68, 0.54)]),
    },
    7: {
        "3-2-1": _build([("DEF", 3, 0.22, 0.58), ("MID", 2, 0.47, 0.46), ("FWD", 1, 0.71, 0.0)]),
        "2-3-1": _build([("DEF", 2, 0.22, 0.46), ("MID", 3, 0.47, 0.58), ("FWD", 1, 0.71, 0.0)]),
        "2-2-2": _build([("DEF", 2, 0.22, 0.44), ("MID", 2, 0.47, 0.44), ("FWD", 2, 0.70, 0.40)]),
        "4-2": _build([("DEF", 4, 0.22, 0.66), ("FWD", 2, 0.68, 0.40)]),
    },
    8: {
        "3-3-1": _build([("DEF", 3, 0.22, 0.56), ("MID", 3, 0.47, 0.58), ("FWD", 1, 0.72, 0.0)]),
        "4-2-1": _build([("DEF", 4, 0.22, 0.64), ("MID", 2, 0.47, 0.44), ("FWD", 1, 0.72, 0.0)]),
        "2-4-1": _build([("DEF", 2, 0.22, 0.42), ("MID", 4, 0.48, 0.66), ("FWD", 1, 0.72, 0.0)]),
        "3-2-2": _build([("DEF", 3, 0.22, 0.56), ("MID", 2, 0.47, 0.44), ("FWD", 2, 0.70, 0.40)]),
    },
    9: {
        "4-3-1": _build([("DEF", 4, 0.22, 0.64), ("MID", 3, 0.47, 0.56), ("FWD", 1, 0.73, 0.0)]),
        "3-4-1": _build([("DEF", 3, 0.22, 0.56), ("MID", 4, 0.47, 0.66), ("FWD", 1, 0.73, 0.0)]),
        "4-2-2": _build([("DEF", 4, 0.22, 0.64), ("MID", 2, 0.47, 0.44), ("FWD", 2, 0.71, 0.42)]),
        "3-3-2": _build([("DEF", 3, 0.22, 0.56), ("MID", 3, 0.47, 0.56), ("FWD", 2, 0.70, 0.42)]),
    },
    10: {
        "4-4-1": _build([("DEF", 4, 0.22, 0.64), ("MID", 4, 0.47, 0.66), ("FWD", 1, 0.73, 0.0)]),
        "3-5-1": _build([("DEF", 3, 0.22, 0.56), ("MID", 5, 0.48, 0.72), ("FWD", 1, 0.73, 0.0)]),
        "4-3-2": _build([("DEF", 4, 0.22, 0.64), ("MID", 3, 0.47, 0.56), ("FWD", 2, 0.71, 0.42)]),
        "3-4-2": _build([("DEF", 3, 0.22, 0.56), ("MID", 4, 0.47, 0.66), ("FWD", 2, 0.71, 0.42)]),
    },
    11: {
        "4-4-2": _build([("DEF", 4, 0.22, 0.66), ("MID", 4, 0.47, 0.68), ("FWD", 2, 0.72, 0.34)]),
        "4-3-3": _build([("DEF", 4, 0.22, 0.66), ("MID", 3, 0.47, 0.54), ("FWD", 3, 0.72, 0.56)]),
        "4-2-3-1": _build([("DEF", 4, 0.22, 0.66), ("MID", 2, 0.37, 0.38), ("MID", 3, 0.54, 0.58), ("FWD", 1, 0.75, 0.0)]),
        "3-5-2": _build([("DEF", 3, 0.21, 0.56), ("MID", 5, 0.47, 0.72), ("FWD", 2, 0.72, 0.34)]),
        "5-3-2": _build([("DEF", 5, 0.20, 0.72), ("MID", 3, 0.47, 0.54), ("FWD", 2, 0.72, 0.34)]),
        "4-1-2-1-2": _build([("DEF", 4, 0.22, 0.66), ("MID", 1, 0.36, 0.0), ("MID", 2, 0.47, 0.38), ("MID", 1, 0.59, 0.0), ("FWD", 2, 0.73, 0.30)]),
    },
}


def formations_for(players_per_team: int) -> dict[str, list[Slot]]:
    if players_per_team not in FORMATIONS:
        raise ValueError(f"unsupported team size: {players_per_team}")
    return FORMATIONS[players_per_team]


def default_formation(players_per_team: int, preferred: str = "") -> str:
    options = formations_for(players_per_team)
    if preferred in options:
        return preferred
    return next(iter(options))


__all__ = ["FORMATIONS", "Slot", "default_formation", "formations_for"]
