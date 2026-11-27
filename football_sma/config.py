"""Configuration centrale de la simulation.

Toutes les constantes « physiques » et pédagogiques sont ici afin de pouvoir
comparer les configurations avec exactement les mêmes paramètres.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from .attributes import PlayerAttributes

Mode = Literal["reactive", "bdi", "bdi_plan", "hybrid"]

MODES: tuple[Mode, ...] = ("reactive", "bdi", "bdi_plan", "hybrid")

MODE_LABELS: dict[str, str] = {
    "reactive": "RÉACTIF",
    "bdi": "BDI",
    "bdi_plan": "BDI+PLAN",
    "hybrid": "HYBRIDE",
}

VALID_ROLES = ("GK", "DEF", "MID", "FWD")


@dataclass(frozen=True)
class PlayerSpec:
    """Joueur configurable (position normalisée depuis son propre but)."""

    role: str
    position: tuple[float, float]
    speed: float | None = None
    attributes: PlayerAttributes = PlayerAttributes()
    name: str = ""
    number: int = 0
    player_id: str = ""
    positions: tuple[str, ...] = ()


@dataclass
class SimConfig:
    """Paramètres d'un match / d'une expérience."""

    # --- Terrain et effectifs ------------------------------------------------
    width: float = 800.0
    height: float = 500.0
    players_per_team: int = 5
    role_layout: tuple[str, ...] = ("GK", "DEF", "DEF", "MID", "FWD")
    rosters: dict[str, list[PlayerSpec]] | None = None
    goal_width: float = 160.0
    # 0 = profondeur calculée automatiquement (proportionnelle à la largeur).
    goal_depth: float = 0.0

    # --- Géométrie -----------------------------------------------------------
    player_radius: float = 10.0
    ball_radius: float = 7.0
    control_radius: float = 17.0

    # --- Vitesses (unités de terrain par tick) -------------------------------
    speed_min: float = 1.8
    speed_max: float = 2.5
    pass_speed_min: float = 6.0
    pass_speed_max: float = 12.0
    shot_speed: float = 15.0
    ball_friction: float = 0.985
    kick_cooldown: int = 3

    # --- Physique du ballon --------------------------------------------------
    ball_mass: float = 0.43
    ball_drag: float = 0.0015
    ball_restitution: float = 0.55
    ball_max_speed: float = 30.0
    dribble_reach: float = 27.0
    dribble_offset: float = 13.0
    control_loss_distance: float = 48.0
    touch_cooldown: int = 3
    dribble_speed_factor: float = 1.35

    # --- Duels / tacles ------------------------------------------------------
    tackle_radius: float = 30.0
    tackle_cooldown: int = 10
    tackle_chance: float = 0.30
    tackle_def_bonus: float = 0.15
    gk_dive_speed_factor: float = 1.25
    gk_rush_distance: float = 95.0
    gk_rush_speed_factor: float = 1.30
    gk_hand_area_width_factor: float = 0.18
    gk_hand_area_height_factor: float = 0.46

    # --- Duels / récupération du ballon -------------------------------------
    duel_contact_margin: float = 6.0
    duel_cooldown: int = 12
    loose_ball_lock: int = 4
    stumble_ticks: int = 10
    fall_ticks: int = 24
    control_cooldown: int = 3
    loose_speed_base: float = 2.4
    loose_speed_edge_factor: float = 0.10
    loose_speed_charge_factor: float = 0.18
    loose_speed_momentum_factor: float = 0.35
    loose_speed_strength_factor: float = 0.025
    loose_speed_random: float = 0.35
    loose_speed_min: float = 1.5
    loose_speed_max: float = 9.0

    # --- Seuils tactiques ----------------------------------------------------
    min_shot_xg: float = 0.12
    min_pass_score: float = 0.52

    # --- Déroulement ---------------------------------------------------------
    sides_swapped: bool = False
    max_ticks: int = 2000
    goal_pause_ticks: int = 90
    mode: Mode = "hybrid"
    seed: int | None = None
    collect_interval: int = 10
    collect_data: bool = True
    record_trace: bool = False

    # --- Apprentissage -------------------------------------------------------
    learn: bool = False
    alpha: float = 0.2
    gamma: float = 0.95
    epsilon: float = 0.2
    epsilon_min: float = 0.05
    epsilon_decay: float = 0.995

    # --- Formation (x normalisé depuis son propre but, y normalisé) ----------
    formation: dict[str, tuple[tuple[float, float], ...]] = field(
        default_factory=lambda: {
            "GK": ((0.055, 0.50),),
            "DEF": ((0.24, 0.30), (0.24, 0.70)),
            "MID": ((0.44, 0.50),),
            "FWD": ((0.66, 0.50),),
        }
    )

    # --- Récompenses pédagogiques (TP5) --------------------------------------
    rewards: dict[str, float] = field(
        default_factory=lambda: {
            "goal": 20.0,
            "goal_team_bonus": 4.0,
            "pass_progressive": 3.0,
            "pass_success": 1.0,
            "shot_zone_entry": 2.0,
            "ball_loss": -6.0,
            "long_shot_miss": -3.0,
            "bad_shot": -2.0,
            "key_pass": 2.0,
            "tackle": 1.5,
            "neutral": 0.0,
        }
    )

    # ------------------------------------------------------------------ flags
    @property
    def use_bdi(self) -> bool:
        """Le mode active-t-il les désirs / intentions ?"""
        return self.mode in ("bdi", "bdi_plan", "hybrid")

    @property
    def use_planning(self) -> bool:
        return self.mode in ("bdi_plan", "hybrid")

    @property
    def use_communication(self) -> bool:
        return self.mode == "hybrid"

    @property
    def use_learning(self) -> bool:
        """Q-learning actif (uniquement en hybride)."""
        return self.mode == "hybrid"

    @property
    def training(self) -> bool:
        """Apprentissage effectif (hybride + learn=True)."""
        return self.use_learning and self.learn

    @property
    def attack_sign(self) -> dict[str, int]:
        """+1 : attaque vers la droite, -1 : vers la gauche."""
        red = -1 if self.sides_swapped else 1
        return {"Red": red, "Blue": -red}

    # ------------------------------------------------------------------ utils
    @property
    def goal_top(self) -> float:
        return (self.height - self.goal_width) / 2.0

    @property
    def goal_bottom(self) -> float:
        return (self.height + self.goal_width) / 2.0

    def own_goal_x(self, team: str) -> float:
        red_goal = self.width if self.sides_swapped else 0.0
        return red_goal if team == "Red" else self.width - red_goal

    def opponent_goal_x(self, team: str) -> float:
        return self.width - self.own_goal_x(team)

    def resolve_position(
        self, team: str, normalized: tuple[float, float]
    ) -> tuple[float, float]:
        """Convertit (x depuis son but, y) en coordonnées terrain."""
        x = self.own_goal_x(team) + normalized[0] * (
            self.opponent_goal_x(team) - self.own_goal_x(team)
        )
        y = normalized[1] * self.height
        return (x, y)

    # ------------------------------------------------------------- JSON
    @classmethod
    def from_json(cls, path: str | Path) -> "SimConfig":
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("le fichier de configuration doit contenir un objet JSON")
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SimConfig":
        field_data = data.get("field", {})
        ball_data = data.get("ball", {})
        sim_data = data.get("simulation", {})
        duel_data = data.get("duels", {})
        goalkeeper_data = data.get("goalkeeper", {})
        tactical_data = data.get("tactics", {})

        width = float(field_data.get("width", 800.0))
        height = float(field_data.get("height", 500.0))
        if width <= 0 or height <= 0:
            raise ValueError("width et height doivent être strictement positifs")

        player_scale = float(data.get("player_speed_scale", 1.0))
        ball_scale = float(data.get("ball_speed_scale", 1.0))
        pass_min = float(ball_data.get("pass_speed_min", 6.0)) * ball_scale
        pass_max = float(ball_data.get("pass_speed_max", 12.0)) * ball_scale
        shot_speed = float(ball_data.get("shot_speed", 15.0)) * ball_scale
        if pass_min > pass_max:
            raise ValueError("pass_speed_min doit être <= pass_speed_max")

        rosters = None
        teams_data = data.get("teams")
        coordinates = str(data.get("coordinates", "own_goal")).lower()
        if coordinates not in ("own_goal", "field", "absolute"):
            raise ValueError(
                "coordinates doit valoir 'own_goal', 'field' ou 'absolute'"
            )

        if teams_data is not None:
            rosters = {}
            for team in ("Red", "Blue"):
                entries = teams_data.get(team)
                if not isinstance(entries, list) or not entries:
                    raise ValueError(
                        f"teams.{team} doit être une liste non vide de joueurs"
                    )
                specs: list[PlayerSpec] = []
                for index, entry in enumerate(entries):
                    role = str(entry.get("role", "MID")).upper()
                    if role not in VALID_ROLES:
                        raise ValueError(
                            f"teams.{team}[{index}] : rôle inconnu {role!r}"
                        )
                    attributes = PlayerAttributes.from_dict(entry.get("attributes"))
                    raw_speed = entry.get("speed")
                    if raw_speed is None:
                        speed = 0.9 + attributes.pace * 0.024
                    else:
                        speed = float(raw_speed)
                    speed *= player_scale
                    if speed <= 0:
                        raise ValueError(
                            f"teams.{team}[{index}] : speed doit être > 0"
                        )
                    position = entry.get("position")
                    if isinstance(position, dict):
                        px = float(position.get("x", 0.5))
                        py = float(position.get("y", 0.5))
                    elif isinstance(position, (list, tuple)) and len(position) == 2:
                        px = float(position[0])
                        py = float(position[1])
                    else:
                        raise ValueError(
                            f"teams.{team}[{index}] : position attendue [x, y]"
                        )

                    if coordinates == "absolute":
                        if not (0.0 <= px <= width and 0.0 <= py <= height):
                            raise ValueError(
                                f"teams.{team}[{index}] : position absolue hors terrain"
                            )
                        px_field = px / width
                        py_norm = py / height
                    else:
                        if not (0.0 <= px <= 1.0 and 0.0 <= py <= 1.0):
                            raise ValueError(
                                f"teams.{team}[{index}] : position normalisée hors [0,1]"
                            )
                        px_field = px
                        py_norm = py

                    if coordinates == "own_goal":
                        x_norm = px_field
                    else:
                        # 'field' / 'absolute' : x est mesuré depuis la gauche.
                        x_norm = px_field if team == "Red" else 1.0 - px_field
                    specs.append(
                        PlayerSpec(role, (x_norm, py_norm), speed, attributes)
                    )
                rosters[team] = specs

        config = cls(
            width=width,
            height=height,
            goal_width=float(field_data.get("goal_width", 160.0)),
            goal_depth=float(field_data.get("goal_depth", 0.0)),
            player_radius=float(field_data.get("player_radius", 10.0)),
            ball_radius=float(ball_data.get("radius", 7.0)),
            control_radius=float(field_data.get("control_radius", 17.0)),
            speed_min=float(data.get("speed_min", 1.8)) * player_scale,
            speed_max=float(data.get("speed_max", 2.5)) * player_scale,
            pass_speed_min=pass_min,
            pass_speed_max=pass_max,
            shot_speed=shot_speed,
            ball_friction=float(
                ball_data.get("friction", ball_data.get("ball_friction", 0.985))
            ),
            ball_mass=float(ball_data.get("mass", 0.43)),
            ball_drag=float(ball_data.get("drag", 0.0015)),
            ball_restitution=float(ball_data.get("restitution", 0.55)),
            ball_max_speed=float(ball_data.get("max_speed", 30.0)) * ball_scale,
            dribble_reach=float(ball_data.get("dribble_reach", 27.0)),
            dribble_offset=float(ball_data.get("dribble_offset", 13.0)),
            control_loss_distance=float(ball_data.get("control_loss_distance", 48.0)),
            touch_cooldown=int(ball_data.get("touch_cooldown", 3)),
            dribble_speed_factor=float(ball_data.get("dribble_speed_factor", 1.35)),
            kick_cooldown=int(ball_data.get("kick_cooldown", 3)),
            tackle_radius=float(duel_data.get("tackle_radius", 30.0)),
            tackle_cooldown=int(duel_data.get("tackle_cooldown", 10)),
            tackle_chance=float(duel_data.get("tackle_chance", 0.30)),
            tackle_def_bonus=float(duel_data.get("tackle_def_bonus", 0.15)),
            gk_dive_speed_factor=float(
                goalkeeper_data.get("dive_speed_factor", 1.25)
            ),
            gk_rush_distance=float(goalkeeper_data.get("rush_distance", 95.0)),
            gk_rush_speed_factor=float(
                goalkeeper_data.get("rush_speed_factor", 1.30)
            ),
            gk_hand_area_width_factor=float(
                goalkeeper_data.get("hand_area_width_factor", 0.18)
            ),
            gk_hand_area_height_factor=float(
                goalkeeper_data.get("hand_area_height_factor", 0.46)
            ),
            duel_contact_margin=float(duel_data.get("contact_margin", 6.0)),
            duel_cooldown=int(duel_data.get("cooldown", 12)),
            loose_ball_lock=int(duel_data.get("loose_ball_lock", 4)),
            stumble_ticks=int(duel_data.get("stumble_ticks", 10)),
            fall_ticks=int(duel_data.get("fall_ticks", 24)),
            control_cooldown=int(duel_data.get("control_cooldown", 3)),
            loose_speed_base=float(duel_data.get("loose_speed_base", 2.4)),
            loose_speed_edge_factor=float(
                duel_data.get("loose_speed_edge_factor", 0.10)
            ),
            loose_speed_charge_factor=float(
                duel_data.get("loose_speed_charge_factor", 0.18)
            ),
            loose_speed_momentum_factor=float(
                duel_data.get("loose_speed_momentum_factor", 0.35)
            ),
            loose_speed_strength_factor=float(
                duel_data.get("loose_speed_strength_factor", 0.025)
            ),
            loose_speed_random=float(duel_data.get("loose_speed_random", 0.35)),
            loose_speed_min=float(duel_data.get("loose_speed_min", 1.5)),
            loose_speed_max=float(duel_data.get("loose_speed_max", 9.0)),
            min_shot_xg=float(tactical_data.get("min_shot_xg", 0.12)),
            min_pass_score=float(tactical_data.get("min_pass_score", 0.52)),
            max_ticks=int(sim_data.get("max_ticks", 2000)),
            goal_pause_ticks=int(sim_data.get("goal_pause_ticks", 90)),
            mode=str(sim_data.get("mode", "hybrid")),
            seed=sim_data.get("seed"),
            collect_interval=int(sim_data.get("collect_interval", 10)),
            collect_data=bool(sim_data.get("collect_data", True)),
            record_trace=bool(sim_data.get("record_trace", False)),
            learn=bool(sim_data.get("learn", False)),
            epsilon=float(sim_data.get("epsilon", 0.2)),
            epsilon_min=float(sim_data.get("epsilon_min", 0.05)),
            epsilon_decay=float(sim_data.get("epsilon_decay", 0.995)),
            alpha=float(sim_data.get("alpha", 0.2)),
            gamma=float(sim_data.get("gamma", 0.95)),
            rosters=rosters,
            players_per_team=len(rosters["Red"]) if rosters else 5,
            role_layout=(
                tuple(spec.role for spec in rosters["Red"]) if rosters else (
                    "GK", "DEF", "DEF", "MID", "FWD"
                )
            ),
        )
        return config

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"mode inconnu : {self.mode!r} (attendu : {MODES})")
        if self.goal_depth <= 0.0:
            # Un filet assez profond pour que le ballon y reste visible.
            self.goal_depth = max(30.0, self.goal_width * 0.30)
        if self.rosters is not None:
            for team in ("Red", "Blue"):
                specs = self.rosters.get(team)
                if not specs:
                    raise ValueError(f"rosters.{team} doit contenir au moins un joueur")
                for index, spec in enumerate(specs):
                    if spec.role not in VALID_ROLES:
                        raise ValueError(
                            f"rosters.{team}[{index}] : rôle inconnu {spec.role!r}"
                        )
                    if not (0.0 <= spec.position[0] <= 1.0):
                        raise ValueError(
                            f"rosters.{team}[{index}] : position.x hors [0,1]"
                        )
                    if not (0.0 <= spec.position[1] <= 1.0):
                        raise ValueError(
                            f"rosters.{team}[{index}] : position.y hors [0,1]"
                        )
                    if spec.speed is not None and spec.speed <= 0:
                        raise ValueError(
                            f"rosters.{team}[{index}] : speed doit être > 0"
                        )
        else:
            if len(self.role_layout) != self.players_per_team:
                raise ValueError("role_layout doit contenir players_per_team rôles")
            if self.players_per_team % 2 == 0:
                raise ValueError("players_per_team doit être impair (un gardien)")
        if not (0.0 <= self.epsilon <= 1.0):
            raise ValueError("epsilon doit être dans [0, 1]")
        if not (0.0 < self.alpha <= 1.0):
            raise ValueError("alpha doit être dans ]0, 1]")
        if not (0.0 <= self.gamma <= 1.0):
            raise ValueError("gamma doit être dans [0, 1]")
