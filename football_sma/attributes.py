"""Attributs des joueurs (façon jeu de football).

Les valeurs sont sur 0–100.  Elles servent à calculer la vitesse de déplacement,
la puissance et la précision des passes/tirs, la qualité de réception, les duels
et les décisions du gardien.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ATTRIBUTE_DEFAULTS: dict[str, int] = {
    # physiques
    "pace": 65,
    "acceleration": 65,
    "stamina": 70,
    "strength": 65,
    "balance": 65,
    "agility": 65,
    # technique / passe
    "technique": 65,
    "short_passing": 65,
    "long_passing": 60,
    "vision": 60,
    "crossing": 55,
    "ball_control": 65,
    "first_touch": 65,
    "dribbling": 65,
    # finition
    "finishing": 60,
    "shot_power": 65,
    "composure": 60,
    # mental
    "decisions": 60,
    "positioning": 60,
    "off_ball": 60,
    "aggression": 50,
    "work_rate": 60,
    # défense
    "defensive_awareness": 50,
    "tackling": 50,
    "interception": 50,
    "marking": 50,
    # gardien
    "reflexes": 55,
    "handling": 55,
    "diving": 55,
    "gk_positioning": 55,
    "kicking": 55,
}


@dataclass(frozen=True)
class PlayerAttributes:
    pace: int = 65
    acceleration: int = 65
    stamina: int = 70
    strength: int = 65
    balance: int = 65
    agility: int = 65
    technique: int = 65
    short_passing: int = 65
    long_passing: int = 60
    vision: int = 60
    crossing: int = 55
    ball_control: int = 65
    first_touch: int = 65
    dribbling: int = 65
    finishing: int = 60
    shot_power: int = 65
    composure: int = 60
    decisions: int = 60
    positioning: int = 60
    off_ball: int = 60
    aggression: int = 50
    work_rate: int = 60
    defensive_awareness: int = 50
    tackling: int = 50
    interception: int = 50
    marking: int = 50
    reflexes: int = 55
    handling: int = 55
    diving: int = 55
    gk_positioning: int = 55
    kicking: int = 55
    preferred_foot: str = "right"
    weak_foot: int = 3

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "PlayerAttributes":
        data = data or {}
        values: dict[str, Any] = {}
        for key in ATTRIBUTE_DEFAULTS:
            if key in data:
                values[key] = int(max(0, min(100, float(data[key]))))
        if "preferred_foot" in data:
            foot = str(data["preferred_foot"]).lower()
            values["preferred_foot"] = "left" if foot.startswith("l") else "right"
        if "weak_foot" in data:
            values["weak_foot"] = int(max(1, min(5, int(data["weak_foot"]))))
        return cls(**values)

    def get(self, name: str, default: int = 50) -> int:
        return int(getattr(self, name, default))

    def normalized(self, name: str, default: int = 50) -> float:
        return self.get(name, default) / 100.0

    def as_dict(self) -> dict[str, int | str]:
        return {
            key: getattr(self, key)
            for key in (*ATTRIBUTE_DEFAULTS, "preferred_foot", "weak_foot")
        }
