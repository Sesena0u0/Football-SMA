"""Modèle de frappe : la vitesse vient du joueur, pas du ballon.

Le ballon fournit sa masse, sa friction et sa vitesse maximale ; le joueur
fournit la force, la technique et la précision.  Les jeux de football utilisent
le même principe : une statistique de frappe/passe produit une impulsion, puis
la physique du ballon fait le reste.
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from .agents import PlayerAgent
    from .model import SoccerModel


PASS_TYPES = ("short", "long", "through", "back", "sideways", "cross", "lofted")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def pass_speed(
    passer: "PlayerAgent",
    distance: float,
    pass_type: str,
    model: "SoccerModel",
) -> float:
    cfg = model.cfg
    attrs = passer.attributes
    if pass_type in ("long", "through", "lofted"):
        skill = attrs.long_passing
    elif pass_type == "cross":
        skill = attrs.crossing
    else:
        skill = attrs.short_passing

    base = distance / 11.0
    power = 0.72 + 0.28 * (attrs.strength / 100.0)
    technique = 0.78 + 0.22 * (skill / 100.0)
    type_factor = {
        "short": 0.86,
        "long": 1.14,
        "through": 1.10,
        "back": 0.80,
        "sideways": 0.86,
        "cross": 1.00,
        "lofted": 1.18,
    }.get(pass_type, 1.0)
    # La fatigue réduit légèrement la puissance.
    fatigue = 0.85 + 0.15 * getattr(passer, "stamina_factor", 1.0)
    speed = base * power * technique * type_factor * fatigue
    return _clamp(speed, cfg.pass_speed_min, min(cfg.pass_speed_max, cfg.ball_max_speed))


def shot_speed(shooter: "PlayerAgent", model: "SoccerModel") -> float:
    cfg = model.cfg
    attrs = shooter.attributes
    speed = (
        6.0
        + 11.0 * (attrs.shot_power / 100.0)
        + 4.0 * (attrs.technique / 100.0)
        + 3.0 * (attrs.composure / 100.0)
    )
    speed *= 0.9 + 0.1 * getattr(shooter, "stamina_factor", 1.0)
    return _clamp(speed, cfg.pass_speed_min, cfg.ball_max_speed)


def direction_error(
    player: "PlayerAgent",
    pressure: str,
    kind: str,
    distance: float,
    rng: random.Random,
) -> float:
    """Erreur angulaire en radians (technique + pression + distance)."""
    attrs = player.attributes
    if kind == "shot":
        skill = (attrs.finishing * 0.55 + attrs.composure * 0.45) / 100.0
        base = 0.105
    elif kind in ("long", "through", "lofted"):
        skill = (attrs.long_passing * 0.55 + attrs.vision * 0.45) / 100.0
        base = 0.10
    else:
        skill = (attrs.short_passing * 0.6 + attrs.technique * 0.4) / 100.0
        base = 0.08

    error = base * (1.0 - skill) + 0.035 * (1.0 if pressure == "HIGH" else 0.0)
    error += min(0.03, distance / 12000.0)
    return rng.gauss(0.0, max(0.002, error))


def rotate_towards(
    start: tuple[float, float],
    target: tuple[float, float],
    angle_error: float,
) -> tuple[float, float]:
    dx = target[0] - start[0]
    dy = target[1] - start[1]
    distance = math.hypot(dx, dy) or 1.0
    angle = math.atan2(dy, dx) + angle_error
    return (
        start[0] + math.cos(angle) * distance,
        start[1] + math.sin(angle) * distance,
    )
