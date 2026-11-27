"""Le ballon.

Le ballon est un agent Mesa (il a une position) mais sa physique est pilotée par
le modèle.  Deux régimes :

- **porté** : ``owner`` est un joueur, le ballon est collé devant lui ;
- **libre** : le ballon vole (passe/tir), subit la friction et peut être capturé.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import mesa

if TYPE_CHECKING:  # pragma: no cover
    from .model import SoccerModel


class Ball(mesa.Agent):
    def __init__(self, model: "SoccerModel") -> None:
        super().__init__(model)
        cfg = model.cfg
        self.velocity = [0.0, 0.0]
        self.friction = cfg.ball_friction
        self.radius = cfg.ball_radius
        self.mass = cfg.ball_mass
        self.drag = cfg.ball_drag
        self.restitution = cfg.ball_restitution
        self.max_speed = cfg.ball_max_speed
        self.owner = None
        self.last_touch = None
        self.last_kick_context: tuple[Any, str] | None = None
        self.kick_cooldown = 0
        self.loose_lock = 0
        self.touch_cooldown = 0
        self.is_shot = False
        self.shot_target: tuple[float, float] | None = None
        self.shot_tick = -1
        self.shot_distance = 0.0
        # Attributs neutres pour les reporters Mesa.
        self.team = ""
        self.role = "BALL"
        self.intention = None
        self.last_action = None
        self.last_reward = 0.0

    # ------------------------------------------------------------------ utils
    @property
    def free(self) -> bool:
        return self.owner is None

    def speed(self) -> float:
        return math.hypot(self.velocity[0], self.velocity[1])

    def attach_to(self, player) -> None:
        self.owner = player
        self.velocity = [0.0, 0.0]
        self.kick_cooldown = 0
        self.loose_lock = 0
        self.touch_cooldown = 0
        self.last_touch = player
        self.is_shot = False
        self.shot_target = None

    def release(self) -> None:
        self.owner = None
        self.is_shot = False
        self.shot_target = None

    # Physique gérée dans SoccerModel._step_ball : ce step est un no-op.
    def step(self) -> None:  # pragma: no cover - jamais planifié
        return None
