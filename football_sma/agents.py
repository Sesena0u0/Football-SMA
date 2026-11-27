"""Joueur — orchestrateur des capacités TP0 → TP6.

Le joueur ne décide pas « en vrac » : ``step`` enchaîne explicitement les
modules, dans l'ordre d'arbitrage du sujet :

    perception → révision → messages → urgence réactive → BDI → planification
    → choix (règles ou Q) → exécution → trace

C'est ce qui rend l'architecture observable et explicable.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import mesa

from . import goalkeeper, movement, tactics
from .attributes import PlayerAttributes
from .behaviours import (
    Action,
    fsm_action,
    production_decision,
    reactive_layer,
    update_fsm_state,
)
from .beliefs import BeliefBase
from .learning import QLearner
from .messages import CONFIRM, INFORM, PROPOSE, REQUEST, Message
from .planning import (
    ACTIONS_BY_NAME,
    BALL_ADVANCED,
    BALL_DEFENSIVE,
    BALL_MIDDLE,
    HAS_BALL,
    MATE_FREE,
    PlannedAction,
    applicable,
    detect_conflicts,
    plan_for_intention,
    resolve_conflicts,
)

if TYPE_CHECKING:  # pragma: no cover
    from .model import SoccerModel


PLAN_TO_ACTION = {
    "DRIBBLE_FORWARD": "DRIBBLE",
    "PASS_FORWARD": "PASS",
    "SHOOT": "SHOOT",
    "RUN_INTO_SPACE": "RUN_INTO_SPACE",
}

ACTION_TO_PLAN = {value: key for key, value in PLAN_TO_ACTION.items()}


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


class PlayerAgent(mesa.Agent):
    def __init__(
        self,
        model: "SoccerModel",
        team: str,
        role: str,
        slot: int,
        home_pos: tuple[float, float],
        speed: float,
        attributes: PlayerAttributes | None = None,
        name: str = "",
        number: int = 0,
        player_id: str = "",
        positions: tuple[str, ...] = (),
    ) -> None:
        super().__init__(model)
        cfg = model.cfg
        self.team = team
        self.role = role
        self.slot = slot
        self.home_pos = home_pos
        self.speed = speed
        self.attributes = attributes or PlayerAttributes()
        self.name = name
        self.number = number
        self.player_id = player_id
        self.natural_positions = positions or (role,)
        self.display_name = name or f"{team} {role}{slot}"
        self.radius = cfg.player_radius
        self.opponent_team = "Blue" if team == "Red" else "Red"
        self.attack_sign = 1 if team == "Red" else -1

        # --- BDI ---------------------------------------------------------
        self.beliefs = BeliefBase()
        self.beliefs.revise("role", role, "self", 0, 1.0)
        self.beliefs.revise("team", team, "self", 0, 1.0)
        self.beliefs.revise("fatigue", 0.0, "self", 0, 1.0)
        self.desires: list[str] = []
        self.intention: str | None = None
        self.intention_start_score = 0
        self.desires_history: list[list[str]] = []

        # --- Planification ----------------------------------------------
        self.current_plan: list[str] = []
        self.plan_computed_for: str | None = None
        self.team_plan: list[PlannedAction] = []

        # --- Communication ----------------------------------------------
        self.inbox: list[Message] = []
        self.pending_requests: list[Message] = []
        self.proposals: list[Message] = []
        self.pass_confirmed_by: int | None = None
        self.confirmed_for: int | None = None
        self.informed_marked = False
        self.last_request_tick = -999
        self.recent_pass_targets: list[int] = []
        self.recent_pass_types: list[str] = []

        # --- Explicabilité ----------------------------------------------
        self.state = "CHASE"
        self.last_rule: str | None = None
        self.last_action: Action | None = None
        self.last_module = ""
        self.last_reason = ""
        self.last_reward = 0.0
        self.last_rl_state: Any | None = None
        self.last_action_name: str | None = None
        self.last_action_tick = -999

        # --- Apprentissage ----------------------------------------------
        self.learner: QLearner | None = None
        if cfg.use_learning:
            self.learner = QLearner(
                actions=["PASS", "DRIBBLE", "SHOOT"],
                alpha=cfg.alpha,
                gamma=cfg.gamma,
                epsilon=cfg.epsilon if cfg.learn else 0.0,
            )

        # --- Déplacement ------------------------------------------------
        self.prev_pos = home_pos
        self.move_target = home_pos
        self.velocity = (0.0, 0.0)
        self.heading = 0.0
        self.was_advanced = False
        self.protect_ticks = 0
        self.tackle_cooldown = 0
        self.gk_state = "READY"
        self.gk_timer = 0
        self.gk_recover = 0
        self.gk_hold = 0
        self.gk_anim_ticks = 0
        self.gk_save_type = ""
        self.gk_distribute_cooldown = 0
        self.gk_dive_dir = 0
        self.gk_dive_target: tuple[float, float] | None = None
        self.duel_state = "NONE"
        self.duel_timer = 0
        self.control_cooldown = 0
        self.feint_ticks = 0

        # Petit flottement autour du poste : évite l'effet « robot ».
        self.roam_offset = (0.0, 0.0)
        self.roam_target = (0.0, 0.0)
        self.roam_radius = {"GK": 0.0, "DEF": 16.0, "MID": 24.0, "FWD": 32.0}.get(
            role, 18.0
        )

        # Cache tactique : recalculé une fois par tick et par joueur.
        self._tactical_tick = -1
        self._shot_cache = None
        self._pass_cache = None
        self._dribble_cache = None
        self._dribble_options_cache = None
        self._team_cache_tick = -1
        self._chaser_cache = False
        self._pressing_cache = False
        self._role_pos_cache = None

    # ================================================================ état
    @property
    def has_ball(self) -> bool:
        return self.model.ball.owner is self

    @property
    def own_goal(self) -> tuple[float, float]:
        cfg = self.model.cfg
        return (cfg.own_goal_x(self.team), cfg.height / 2.0)

    @property
    def opponent_goal(self) -> tuple[float, float]:
        cfg = self.model.cfg
        return (cfg.opponent_goal_x(self.team), cfg.height / 2.0)

    @property
    def goal_distance(self) -> float:
        return _dist(self.pos, self.opponent_goal)

    @property
    def progress(self) -> float:
        """0 = son propre but, 1 = le but adverse."""
        cfg = self.model.cfg
        own = cfg.own_goal_x(self.team)
        opp = cfg.opponent_goal_x(self.team)
        return max(0.0, min(1.0, (self.pos[0] - own) / (opp - own)))

    @property
    def pressure(self) -> str:
        return self.beliefs.get("pressure", "LOW")

    @property
    def zone_label(self) -> str:
        progress = self.progress
        if progress < 0.34:
            return "DEFENSIVE"
        if progress < 0.67:
            return "MIDDLE"
        return "ATTACKING"

    @property
    def revision_count(self) -> int:
        return self.beliefs.revision_count

    def is_open(self, threshold: float = 70.0) -> bool:
        _other, distance = self.model.nearest_player(
            self.pos, team=self.opponent_team, exclude=self
        )
        return distance > threshold

    def is_closest_to_ball(self) -> bool:
        distance = _dist(self.pos, self.model.ball.pos)
        return all(
            distance <= _dist(mate.pos, self.model.ball.pos)
            for mate in self.model.team_players[self.team]
        )

    def is_chaser(self) -> bool:
        """Ce joueur est-il autorisé à chasser le ballon libre ?"""
        self._ensure_team_cache()
        return self._chaser_cache

    def is_pressing(self) -> bool:
        """Ce joueur est-il le pressing player de son équipe ?"""
        self._ensure_team_cache()
        return self._pressing_cache

    def _ensure_team_cache(self) -> None:
        if self._team_cache_tick != self.model.match_tick:
            self._team_cache_tick = self.model.match_tick
            self._chaser_cache = self.unique_id in tactics.chaser_ids(
                self.model, self.team
            )
            self._pressing_cache = (
                tactics.pressing_player(self.model, self.team) is self
            )
            self._role_pos_cache = None

    def role_position(self) -> tuple[float, float]:
        self._ensure_team_cache()
        if self._role_pos_cache is None:
            self._role_pos_cache = tactics.role_position(self)
        return self._role_pos_cache

    def update_duel_state(self) -> None:
        if self.control_cooldown > 0:
            self.control_cooldown -= 1
        if self.feint_ticks > 0:
            self.feint_ticks -= 1
        if self.duel_state in ("STUMBLE", "FALL"):
            if self.duel_timer > 0:
                self.duel_timer -= 1
            if self.duel_timer <= 0:
                if self.duel_state == "FALL":
                    self.duel_state = "RECOVER"
                    self.duel_timer = 5
                else:
                    self.duel_state = "NONE"
        elif self.duel_state == "RECOVER":
            self.duel_timer -= 1
            if self.duel_timer <= 0:
                self.duel_state = "NONE"

    def movement_speed(self) -> float:
        if self.duel_state == "FALL":
            return 0.0
        base = self.speed
        if self.duel_state == "STUMBLE":
            return base * 0.45
        if self.duel_state == "RECOVER":
            return base * 0.62
        if self.has_ball:
            dribbling = self.attributes.dribbling / 100.0
            factor = 0.78 + 0.12 * dribbling
            if self.protect_ticks > 0:
                factor *= 0.72
            if self.pressure == "HIGH":
                factor *= 0.92
            base *= factor
        return base

    def update_roam(self) -> None:
        """Petit déplacement erratique dans la zone, pour éviter l'effet robot."""
        if self.role == "GK" or self.roam_radius <= 0:
            return
        if self.model.prng.random() < 0.035:
            angle = self.model.prng.uniform(0.0, 2.0 * math.pi)
            radius = self.model.prng.uniform(0.0, self.roam_radius)
            self.roam_target = (
                math.cos(angle) * radius,
                math.sin(angle) * radius,
            )
        ox, oy = self.roam_offset
        tx, ty = self.roam_target
        self.roam_offset = (ox + (tx - ox) * 0.10, oy + (ty - oy) * 0.10)
        self._role_pos_cache = None

    # ========================================================== perception
    def best_mate(self):
        """Meilleure cible de passe (ou None), évaluée tactiquement."""
        option = tactics.best_pass_option(self.model, self)
        if option is not None:
            return option.receiver
        return None

    def best_mate_free(self) -> bool:
        option = tactics.best_pass_option(self.model, self)
        return option is not None and option.receiver_open > 38.0

    # ------------------------------------------------------ évaluation tactique
    def _ensure_tactical_cache(self) -> None:
        if self._tactical_tick != self.model.match_tick:
            self._tactical_tick = self.model.match_tick
            self._shot_cache = None
            self._pass_cache = None
            self._dribble_cache = None
            self._dribble_options_cache = None

    def shot_quality(self) -> tactics.ShotQuality:
        self._ensure_tactical_cache()
        if self._shot_cache is None:
            self._shot_cache = tactics.shot_quality(self.model, self)
        return self._shot_cache

    def pass_options(self) -> list[tactics.PassOption]:
        self._ensure_tactical_cache()
        if self._pass_cache is None:
            self._pass_cache = tactics.pass_options(self.model, self)
        return self._pass_cache

    def best_pass_option(self) -> tactics.PassOption | None:
        options = self.pass_options()
        return options[0] if options else None

    def dribble_quality(self) -> float:
        self._ensure_tactical_cache()
        if self._dribble_cache is None:
            self._dribble_cache = tactics.dribble_quality(self.model, self)
        return self._dribble_cache

    def best_dribble_option(self) -> tactics.DribbleOption | None:
        self._ensure_tactical_cache()
        if self._dribble_options_cache is None:
            self._dribble_options_cache = tactics.dribble_options(self.model, self)
        options = self._dribble_options_cache
        return options[0] if options else None

    def dribble_options(self) -> list[tactics.DribbleOption]:
        self._ensure_tactical_cache()
        if self._dribble_options_cache is None:
            self._dribble_options_cache = tactics.dribble_options(self.model, self)
        return self._dribble_options_cache

    def should_feint(self) -> bool:
        if not self.has_ball:
            return False
        option = self.best_dribble_option()
        if option is None or option.name not in (
            "CUT_LEFT",
            "CUT_RIGHT",
            "LEFT",
            "RIGHT",
        ):
            return False
        opponent, distance = self.model.nearest_player(
            self.pos, team=self.opponent_team, exclude=self
        )
        return opponent is not None and distance < 62.0 and option.space > 24.0

    def _opponent_goalkeeper(self):
        return next(
            (p for p in self.model.team_players[self.opponent_team] if p.role == "GK"),
            None,
        )

    def must_shoot(self) -> bool:
        """Occasion nette : le porteur ne doit pas la refuser."""
        if not self.has_ball:
            return False
        shot = self.shot_quality()
        return (
            shot.defenders_in_cone == 0
            and shot.distance <= 320.0
            and shot.angle_deg >= 18.0
            and shot.xg >= 0.08
        )

    def should_shoot(self) -> bool:
        if not self.has_ball:
            return False
        shot = self.shot_quality()
        cfg = self.model.cfg
        if shot.defenders_in_cone > 2:
            return False
        if self.must_shoot():
            return True

        goalkeeper = self._opponent_goalkeeper()
        goal_x = cfg.opponent_goal_x(self.team)
        gk_depth = (
            abs(goalkeeper.pos[0] - goal_x) if goalkeeper is not None else 0.0
        )
        gk_off_line = gk_depth > max(48.0, cfg.width * 0.07)
        urgency = float(getattr(self.model, "attack_urgency", 0.0))

        # Un tir de loin n'est accepté que si la distance reste raisonnable.
        # L'urgence peut baisser le seuil de qualité, pas supprimer la limite.
        max_distance = max(180.0, cfg.width * 0.22)
        if urgency > 0.75:
            max_distance *= 1.15
        if (
            shot.xg >= cfg.min_shot_xg
            and shot.distance <= max_distance
            and (not gk_off_line or shot.distance <= 300.0)
        ):
            return True
        if shot.distance < 170.0 and shot.xg >= 0.07:
            return True
        if gk_off_line and shot.distance < 300.0 and shot.xg >= 0.05:
            return True

        # Sinon, comparer avec la possibilité d'avancer en dribble.
        dribble = self.best_dribble_option()
        if (
            shot.distance > 170.0
            and dribble is not None
            and dribble.score > 0.60
            and not gk_off_line
            and urgency < 0.80
        ):
            return False
        return False

    def should_round_keeper(self) -> bool:
        if not self.has_ball:
            return False
        goalkeeper = self._opponent_goalkeeper()
        if goalkeeper is None:
            return False
        goal_x = self.model.cfg.opponent_goal_x(self.team)
        gk_from_goal = abs(goalkeeper.pos[0] - goal_x)
        # Sa position de formation n'est pas une « sortie ».
        if gk_from_goal < max(55.0, self.model.cfg.width * 0.075):
            return False
        if self.goal_distance > 230.0:
            return False
        option = self.best_dribble_option()
        if option is None or option.name not in ("LEFT", "RIGHT", "CUT_LEFT", "CUT_RIGHT"):
            return False
        return option.space > 26.0

    def forward_dribble_option(self) -> "tactics.DribbleOption | None":
        for option in self.dribble_options():
            if option.name == "FORWARD":
                return option
        return None

    def can_break_defense(self) -> bool:
        """Un couloir devant permet-il de progresser sans passe de sécurité ?"""
        if not self.has_ball:
            return False
        forward = self.forward_dribble_option()
        if forward is None:
            return False
        return (
            forward.space >= 30.0
            and forward.progress >= 0.015
            and forward.score >= 0.55
        )

    def round_keeper_target(self) -> tuple[float, float]:
        cfg = self.model.cfg
        goalkeeper = self._opponent_goalkeeper()
        goal_x = cfg.opponent_goal_x(self.team)
        center_y = cfg.height / 2.0
        if goalkeeper is None:
            return (goal_x, center_y)
        side = 1.0 if goalkeeper.pos[1] >= center_y else -1.0
        target_y = center_y + side * (cfg.goal_width / 2.0 - 18.0)
        target_x = goal_x - self.attack_sign * 32.0
        return (
            max(self.radius, min(cfg.width - self.radius, target_x)),
            max(self.radius, min(cfg.height - self.radius, target_y)),
        )

    def tactical_scores(self) -> tactics.TacticalScores:
        return tactics.TacticalScores(
            shot=self.shot_quality(),
            best_pass=self.best_pass_option(),
            dribble=self.dribble_quality(),
        )

    def perceive(self) -> dict[str, Any]:
        ball = self.model.ball
        owner = ball.owner
        _nearest, opp_distance = self.model.nearest_player(
            self.pos, team=self.opponent_team, exclude=self
        )
        # Les options de passe ne sont utiles qu'au porteur : on évite de
        # calculer tout le voisinage pour les 21 autres joueurs.
        mate = self.best_mate() if self.has_ball else None
        mate_free = False
        if mate is not None:
            _mate_opp, mate_opp_distance = self.model.nearest_player(
                mate.pos, team=self.opponent_team, exclude=mate
            )
            mate_free = mate_opp_distance > 38.0
        return {
            "ball_position": tuple(ball.pos),
            "ball_owner_id": owner.unique_id if owner is not None else None,
            "ball_owner_team": owner.team if owner is not None else None,
            "pressure": "HIGH" if opp_distance < 40.0 else "LOW",
            "nearest_opponent_id": _nearest.unique_id if _nearest is not None else None,
            "nearest_opponent_distance": opp_distance,
            "best_mate_id": mate.unique_id if mate is not None else None,
            "mate_free": mate_free,
            "zone": self.zone_label,
            "goal_distance": self.goal_distance,
        }

    def revise_beliefs_from(self, percept: dict[str, Any]) -> int:
        tick = self.model.match_tick
        updates = [
            ("ball_position", percept["ball_position"], "perception", tick, 1.0),
            ("ball_owner_id", percept["ball_owner_id"], "perception", tick, 1.0),
            ("ball_owner_team", percept["ball_owner_team"], "perception", tick, 1.0),
            ("pressure", percept["pressure"], "perception", tick, 1.0),
            ("nearest_opponent_id", percept["nearest_opponent_id"], "perception", tick, 0.95),
            (
                "nearest_opponent_distance",
                percept["nearest_opponent_distance"],
                "perception",
                tick,
                0.95,
            ),
            ("best_mate_id", percept["best_mate_id"], "deduction", tick, 0.8),
            ("mate_free", percept["mate_free"], "deduction", tick, 0.8),
            ("zone", percept["zone"], "deduction", tick, 0.9),
            ("goal_distance", percept["goal_distance"], "deduction", tick, 0.9),
        ]
        changes = self.beliefs.revise_many(updates)
        if changes:
            self.model.stats["belief_revisions"] += changes
        return changes

    # ================================================================ BDI
    def generate_desires(self) -> list[str]:
        owner = self.model.ball.owner
        if self.has_ball:
            desires = ["SCORE", "KEEP_POSSESSION", "PROGRESS"]
        elif owner is None:
            if self.is_chaser():
                desires = ["RECOVER_BALL"]
            else:
                desires = ["MAINTAIN_SHAPE"]
        elif owner.team == self.team:
            desires = ["OFFER_SUPPORT", "CREATE_SPACE"]
        else:
            if self.is_pressing():
                desires = ["RECOVER_BALL"]
            elif self.role in ("GK", "DEF"):
                desires = ["PROTECT_GOAL"]
            else:
                desires = ["MAINTAIN_SHAPE"]

        if self.role == "GK":
            desires = [d for d in desires if d in ("PROTECT_GOAL", "KEEP_POSSESSION", "OFFER_SUPPORT")]
            if not desires:
                desires = ["PROTECT_GOAL"]
        return desires

    def utility(self, goal: str) -> float:
        pressure = self.pressure
        distance_to_ball = _dist(self.pos, self.model.ball.pos)
        urgency = float(getattr(self.model, "attack_urgency", 0.0))
        if goal == "SCORE":
            score = 70.0
            score += 35.0 if self.role == "FWD" else 10.0
            score += 25.0 if self.progress > 0.60 else 0.0
            score += 20.0 if pressure == "LOW" else 0.0
            score += 30.0 if self.goal_distance < 250 else 0.0
            score += 25.0 * urgency
            return score
        if goal == "KEEP_POSSESSION":
            return (85.0 if pressure == "HIGH" else 45.0) - 15.0 * urgency
        if goal == "PROGRESS":
            return (
                60.0
                + (20.0 if self.role in ("MID", "FWD") else 0.0)
                + 12.0 * urgency
            )
        if goal == "RECOVER_BALL":
            score = 95.0 - min(55.0, distance_to_ball * 0.35)
            score += 15.0 if self.is_closest_to_ball() else 0.0
            return score
        if goal == "OFFER_SUPPORT":
            if self.role == "FWD":
                return 75.0
            if self.role == "MID":
                return 70.0
            if self.role == "DEF":
                return 45.0
            return 10.0
        if goal == "CREATE_SPACE":
            return 50.0
        if goal == "MAINTAIN_SHAPE":
            return 40.0 + (10.0 if self.role in ("DEF", "MID") else 0.0)
        if goal == "PROTECT_GOAL":
            return {"GK": 100.0, "DEF": 100.0, "MID": 75.0, "FWD": 60.0}.get(
                self.role, 60.0
            )
        return 5.0

    def intention_possible(self) -> bool:
        if self.intention is None:
            return False
        owner = self.model.ball.owner
        team_possession = self.has_ball or (
            owner is not None and owner.team == self.team
        )
        if self.intention in ("SCORE", "PROGRESS", "KEEP_POSSESSION"):
            return team_possession
        if self.intention == "RECOVER_BALL":
            if owner is None:
                return self.is_chaser()
            return owner.team != self.team and self.is_pressing()
        if self.intention == "MAINTAIN_SHAPE":
            if owner is None:
                return not self.is_chaser()
            return (
                owner.team != self.team
                and self.role not in ("GK", "DEF")
                and not self.is_pressing()
            )
        if self.intention in ("OFFER_SUPPORT", "CREATE_SPACE"):
            return team_possession
        if self.intention == "PROTECT_GOAL":
            return owner is not None and owner.team != self.team
        return True

    def intention_achieved(self) -> bool:
        if self.intention is None:
            return False
        if self.intention == "SCORE":
            return self.model.score[self.team] > self.intention_start_score
        if self.intention == "PROGRESS":
            return self.progress >= 0.66
        if self.intention == "KEEP_POSSESSION":
            return False
        if self.intention == "RECOVER_BALL":
            owner = self.model.ball.owner
            return owner is not None and owner.team == self.team
        if self.intention == "OFFER_SUPPORT":
            return self.has_ball
        if self.intention == "CREATE_SPACE":
            return self.is_open(80.0)
        if self.intention == "MAINTAIN_SHAPE":
            return False
        if self.intention == "PROTECT_GOAL":
            owner = self.model.ball.owner
            return owner is not None and owner.team == self.team
        return False

    def select_intention(self) -> str | None:
        if (
            self.intention is not None
            and self.intention_possible()
            and not self.intention_achieved()
        ):
            return self.intention

        if self.intention is not None and not self.intention_possible():
            self.model.stats["intentions_abandoned"] += 1

        options = [goal for goal in self.generate_desires() if not self._goal_achieved(goal)]
        if not options:
            new_intention = "HOLD_POSITION"
        else:
            new_intention = max(options, key=lambda goal: self.utility(goal))

        if new_intention != self.intention:
            if self.intention is not None:
                self.model.stats["intention_changes"] += 1
            self.intention = new_intention
            self.intention_start_score = self.model.score[self.team]
            self.current_plan = []
            self.plan_computed_for = None
        return self.intention

    def _goal_achieved(self, goal: str) -> bool:
        saved = self.intention
        self.intention = goal
        achieved = self.intention_achieved()
        self.intention = saved
        return achieved

    # ========================================================== planification
    def symbolic_state(self) -> frozenset[str]:
        state: set[str] = set()
        if self.has_ball:
            state.add(HAS_BALL)
        progress = self.progress
        if progress >= 0.66:
            state.add(BALL_ADVANCED)
        elif progress >= 0.33:
            state.add(BALL_MIDDLE)
        else:
            state.add(BALL_DEFENSIVE)
        if self.has_ball and self.best_mate() is not None and self.best_mate_free():
            state.add(MATE_FREE)
        return frozenset(state)

    def plan_invalid_or_missing(self) -> bool:
        cfg = self.model.cfg
        if not cfg.use_planning or self.intention is None:
            return False
        if self.plan_computed_for != self.intention:
            return True
        if not self.current_plan:
            return False
        # Sous forte pression avec un coéquipier libre, un plan de dribble
        # n'est plus le bon plan : on replanifie une passe.
        if (
            self.pressure == "HIGH"
            and self.current_plan[0] == "DRIBBLE_FORWARD"
            and self.best_mate() is not None
            and self.best_mate_free()
        ):
            return True
        first = ACTIONS_BY_NAME.get(self.current_plan[0])
        if first is None:
            return False
        return not applicable(first, self.symbolic_state())

    def plan_for(self, intention: str | None) -> list[str]:
        if intention is None or not self.has_ball:
            self.plan_computed_for = intention
            return []
        if intention not in ("SCORE", "PROGRESS", "KEEP_POSSESSION"):
            self.plan_computed_for = intention
            return []
        option = self.best_pass_option()
        shot = self.shot_quality()
        dribble = self.dribble_quality()
        prefer_pass = (
            option is not None
            and option.score >= self.model.cfg.min_pass_score
            and (
                self.pressure == "HIGH"
                or option.score > max(0.58, shot.xg * 1.8, dribble + 0.06)
            )
        )
        plan = plan_for_intention(intention, self.symbolic_state(), prefer_pass=prefer_pass)
        self.plan_computed_for = intention
        return plan

    def action_from_plan(self) -> Action:
        if not self.current_plan:
            return self.action_for_intention()
        name = self.current_plan[0]
        action_name = PLAN_TO_ACTION.get(name)
        if action_name is None:
            return self.action_for_intention()
        # Un plan symbolique peut proposer SHOOT, mais la décision tactique
        # réelle doit confirmer que le tir est raisonnable.
        if action_name == "SHOOT" and not self.should_shoot():
            self.current_plan = []
            self.plan_computed_for = None
            return self.action_for_intention()
        return Action(action_name)

    def build_team_plan(self) -> list[PlannedAction]:
        """Plan multi-agent minimal : course du receveur, passe, tir."""
        model = self.model
        if not model.cfg.use_planning or not self.has_ball or self.pass_confirmed_by is None:
            return []
        mate = model.player_by_id(self.pass_confirmed_by)
        if mate is None or mate.team != self.team:
            return []
        tick = model.match_tick
        actions = [
            PlannedAction(mate.unique_id, "RUN_INTO_SPACE", earliest_tick=tick),
            PlannedAction(
                self.unique_id,
                "PASS",
                target_id=mate.unique_id,
                earliest_tick=tick + 1,
            ),
            PlannedAction(mate.unique_id, "SHOOT", earliest_tick=tick + 4),
        ]
        if detect_conflicts(actions):
            model.stats["plan_conflicts"] += 1
        self.team_plan = resolve_conflicts(actions)
        model.team_plans.extend(self.team_plan)
        return self.team_plan

    def action_for_intention(self) -> Action:
        intention = self.intention
        has_ball = self.has_ball
        option = self.best_pass_option() if has_ball else None
        shot = self.shot_quality() if has_ball else None
        dribble = self.dribble_quality() if has_ball else 0.0
        cfg = self.model.cfg

        if self.role == "GK" and self.has_ball:
            if option is not None and option.safe:
                return Action("PASS")
            return Action("DRIBBLE")

        if intention == "SCORE":
            if self.should_round_keeper():
                return Action(
                    "ROUND_KEEPER", target_pos=self.round_keeper_target()
                )
            if self.should_shoot():
                return Action("SHOOT")
            if self.can_break_defense():
                return Action("DRIBBLE")
            if option is not None and option.score >= cfg.min_pass_score:
                return Action("PASS")
            if self.should_feint():
                return Action("FEINT")
            return Action("DRIBBLE")

        if intention == "KEEP_POSSESSION":
            if self.pressure == "HIGH" and option is not None and option.safe:
                return Action("PASS")
            if option is not None and option.score >= 0.66 and option.progress > 0.04:
                return Action("PASS")
            return Action("DRIBBLE") if self.has_ball else Action("CHASE")

        if intention == "PROGRESS":
            if self.has_ball:
                if self.can_break_defense():
                    return Action("DRIBBLE")
                if option is not None and option.score >= cfg.min_pass_score and (
                    self.pressure == "HIGH"
                    or option.score > dribble + 0.06
                ):
                    return Action("PASS")
                if self.should_round_keeper():
                    return Action(
                        "ROUND_KEEPER", target_pos=self.round_keeper_target()
                    )
                if self.should_shoot():
                    return Action("SHOOT")
                if self.should_feint():
                    return Action("FEINT")
                return Action("DRIBBLE")
            return Action("SUPPORT")

        if intention == "RECOVER_BALL":
            owner = self.model.ball.owner
            if owner is None:
                if not self.is_chaser():
                    return Action("HOLD_SHAPE")
            elif not self.is_pressing():
                return Action("HOLD_SHAPE")
            return Action("CHASE")
        if intention == "MAINTAIN_SHAPE":
            return Action("HOLD_SHAPE")
        if intention == "OFFER_SUPPORT":
            return Action("SUPPORT")
        if intention == "CREATE_SPACE":
            return Action("RUN_INTO_SPACE")
        if intention == "PROTECT_GOAL":
            return Action("DEFEND")
        return Action("RETURN_HOME")

    # ========================================================= communication
    def send(
        self,
        performative: str,
        content: str,
        receiver: "PlayerAgent | None" = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        self.model.bus.send(
            Message(
                sender_id=self.unique_id,
                receiver_id=receiver.unique_id if receiver is not None else None,
                performative=performative,
                content=content,
                payload=payload or {},
                tick=self.model.match_tick,
            )
        )
        self.model.stats["messages"] += 1

    def can_do(self, request: str) -> bool:
        if request == "RUN_INTO_SPACE":
            return (
                not self.has_ball
                and self.role != "GK"
                and self.pressure != "HIGH"
            )
        return False

    def process_messages(self) -> None:
        if not self.inbox:
            return
        tick = self.model.match_tick
        for message in self.inbox:
            sender = self.model.player_by_id(message.sender_id)
            if message.performative == INFORM:
                if message.content == "I_AM_MARKED":
                    key = f"mate_{message.sender_id}_marked"
                    changed = self.beliefs.revise(
                        key,
                        True,
                        f"agent:{message.sender_id}",
                        tick,
                        message.payload.get("confidence", 0.9),
                    )
                    if changed:
                        self.model.stats["belief_revisions"] += 1
                    if self.pass_confirmed_by == message.sender_id:
                        self.pass_confirmed_by = None
                        self.beliefs.revise("pass_confirmed", False, "message", tick, 0.9)
                        self.current_plan = []
                        self.plan_computed_for = None
                        self.team_plan = []
                        self.model.stats["plans_invalidated"] += 1
                else:
                    changed = self.beliefs.revise(
                        message.content,
                        message.payload.get("value"),
                        f"agent:{message.sender_id}",
                        tick,
                        message.payload.get("confidence", 0.7),
                    )
                    if changed:
                        self.model.stats["belief_revisions"] += 1
            elif message.performative == REQUEST:
                if self.can_do(message.content):
                    self.pending_requests.append(message)
                    self.confirmed_for = message.sender_id
                    self.informed_marked = False
                    self.send(CONFIRM, message.content, sender, {"tick": tick})
            elif message.performative == PROPOSE:
                self.proposals.append(message)
            elif message.performative == CONFIRM:
                self.pass_confirmed_by = message.sender_id
                self.beliefs.revise("pass_confirmed", True, f"agent:{message.sender_id}", tick, 0.9)
        self.inbox.clear()

    def maybe_communicate(self) -> None:
        if not self.model.cfg.use_communication:
            return
        tick = self.model.match_tick
        if (
            self.has_ball
            and self.intention in ("SCORE", "PROGRESS")
            and tick - self.last_request_tick >= 20
        ):
            mate = self.best_mate()
            if mate is not None and mate.role != "GK":
                self.send(
                    REQUEST,
                    "RUN_INTO_SPACE",
                    mate,
                    {"zone": self.zone_label, "tick": tick},
                )
                self.last_request_tick = tick

        if self.confirmed_for is not None and not self.informed_marked:
            carrier = self.model.player_by_id(self.confirmed_for)
            if carrier is not None and self.pressure == "HIGH":
                self.send(
                    INFORM,
                    "I_AM_MARKED",
                    carrier,
                    {"confidence": 0.9, "tick": tick},
                )
                self.informed_marked = True

    # ============================================================ learning
    def rl_state(self) -> tuple[str, str, bool, bool, bool, str, int]:
        if not self.has_ball:
            return (self.zone_label, self.pressure, False, False, False, "LOW", 0)
        option = self.best_pass_option()
        shot = self.shot_quality()
        mate_free = bool(option is not None and option.receiver_open > 38.0)
        lane_open = bool(
            option is not None and option.safe and option.score >= 0.42
        )
        if shot.xg >= 0.18:
            shot_bin = "HIGH"
        elif shot.xg >= 0.09:
            shot_bin = "MID"
        else:
            shot_bin = "LOW"
        defenders_near = min(
            3,
            sum(
                1
                for opponent in self.model.players
                if opponent.team != self.team
                and _dist(opponent.pos, self.pos) < 90.0
            ),
        )
        return (
            self.zone_label,
            self.pressure,
            bool(self.has_ball),
            mate_free,
            lane_open,
            shot_bin,
            defenders_near,
        )

    def choose_q_action(self, default_action: Action) -> Action:
        if self.learner is None or not self.has_ball:
            return default_action
        if self.must_shoot():
            return Action("SHOOT")
        if self.can_break_defense():
            return Action("DRIBBLE")
        state = self.rl_state()
        # Tant que la table Q est vide, on garde la décision BDI/plan : la démo
        # reste intelligible avant tout entraînement.
        if not self.model.cfg.training and all(
            self.learner.q[(state, action)] == 0.0 for action in self.learner.actions
        ):
            return default_action

        scores = self.tactical_scores()
        candidates: list[str] = []
        if (
            scores.best_pass is not None
            and scores.best_pass.score >= 0.30
            and (scores.best_pass.safe or scores.best_pass.score >= 0.55)
        ):
            candidates.append("PASS")
        if scores.dribble >= 0.22:
            candidates.append("DRIBBLE")
        if scores.shot.xg >= 0.06 and self.should_shoot():
            candidates.append("SHOOT")
        if not candidates:
            return default_action
        name = self.learner.choose_from(state, candidates, self.model.prng)
        return Action(name)

    # ============================================================= exécution
    def _clamp(self, pos: tuple[float, float]) -> tuple[float, float]:
        cfg = self.model.cfg
        x = max(self.radius, min(cfg.width - self.radius, pos[0]))
        y = max(self.radius, min(cfg.height - self.radius, pos[1]))
        return (x, y)

    def _move_toward(self, target: tuple[float, float]) -> float:
        self.move_target = target
        return movement.steer(self, target)

    def _move_away(self, position: tuple[float, float], distance: float = 45.0) -> None:
        dx = self.pos[0] - position[0]
        dy = self.pos[1] - position[1]
        norm = math.hypot(dx, dy)
        if norm < 1e-6:
            dx, dy, norm = float(self.attack_sign), 1.0, 1.0
        target = (self.pos[0] + dx / norm * distance, self.pos[1] + dy / norm * distance)
        # Si on est collé au bord, on repart vers l'intérieur.
        target = (target[0], target[1])
        self._move_toward(self._clamp(target))

    def _support_point(self, forward: float = 130.0) -> tuple[float, float]:
        target = tactics.support_point(self)
        if forward != 130.0:
            target = (
                target[0] + self.attack_sign * (forward - 130.0),
                target[1],
            )
        return self._clamp(target)

    def _defensive_point(self) -> tuple[float, float]:
        return self._clamp(tactics.defensive_point(self))

    def _dribble_target(self) -> tuple[float, float]:
        option = self.best_dribble_option()
        if option is not None:
            return option.target
        cfg = self.model.cfg
        return (cfg.opponent_goal_x(self.team), cfg.height / 2.0)

    def _shoot_target(self) -> tuple[float, float]:
        cfg = self.model.cfg
        goal_x = cfg.opponent_goal_x(self.team)
        center_y = cfg.height / 2.0
        gk = next(
            (p for p in self.model.team_players[self.opponent_team] if p.role == "GK"),
            None,
        )
        if gk is not None:
            side = 1.0 if gk.pos[1] < center_y else -1.0
            y = center_y + side * (cfg.goal_width / 2.0 - 15.0)
        else:
            y = center_y
        y = max(cfg.goal_top + 10.0, min(cfg.goal_bottom - 10.0, y))
        return (goal_x, y)

    def pass_target(self):
        if self.pass_confirmed_by is not None:
            confirmed = self.model.player_by_id(self.pass_confirmed_by)
            if confirmed is not None and confirmed.team == self.team:
                return confirmed
            self.pass_confirmed_by = None
        option = self.best_pass_option()
        if option is None:
            return None
        if option.safe or option.score >= 0.62:
            return option.receiver
        return None

    def execute(self, action: Action) -> None:
        model = self.model
        ball = model.ball

        if action.name.startswith("GK_"):
            goalkeeper.execute(self, action)
            return

        if action.name == "CHASE":
            self._move_toward(tuple(ball.pos))
        elif action.name == "INTERCEPT":
            self._move_toward(tuple(ball.pos))
        elif action.name == "DRIBBLE":
            if self.has_ball:
                target = action.target_pos or self._dribble_target()
                self._move_toward(target)
            else:
                self._move_toward(tuple(ball.pos))
        elif action.name == "FEINT":
            option = self.best_dribble_option()
            target = action.target_pos
            if target is None and option is not None:
                target = option.target
            if target is not None:
                self.feint_ticks = 8
                self._move_toward(target)
            elif self.has_ball:
                self._move_toward(self._dribble_target())
        elif action.name == "ROUND_KEEPER":
            target = action.target_pos or self.round_keeper_target()
            self._move_toward(target)
        elif action.name == "PASS":
            option = self.best_pass_option()
            if self.has_ball and option is not None:
                model.pass_ball(
                    self,
                    option.receiver,
                    pass_type=option.pass_type,
                    target_point=option.target_point,
                )
            elif self.has_ball and self.goal_distance < 260:
                model.shoot_ball(self)
            elif self.has_ball:
                self._move_toward(self._dribble_target())
            else:
                self._move_toward(tuple(ball.pos))
        elif action.name == "SHOOT":
            if self.has_ball:
                model.shoot_ball(self)
            else:
                self._move_toward(tuple(ball.pos))
        elif action.name == "PROTECT_BALL":
            if self.has_ball:
                opponent, _distance = model.nearest_player(
                    self.pos, team=self.opponent_team, exclude=self
                )
                if opponent is not None:
                    away_x = self.pos[0] - opponent.pos[0]
                    away_y = self.pos[1] - opponent.pos[1]
                    norm = math.hypot(away_x, away_y) or 1.0
                    target = (
                        self.pos[0] + away_x / norm * 55.0
                        + self.attack_sign * 20.0,
                        self.pos[1] + away_y / norm * 55.0,
                    )
                    self._move_toward(self._clamp(target))
                else:
                    self._move_toward(self._dribble_target())
            else:
                self._move_toward(tuple(ball.pos))
        elif action.name == "AVOID_COLLISION":
            other, _distance = model.nearest_player(self.pos, exclude=self)
            if other is not None:
                self._move_away(tuple(other.pos), 40.0)
        elif action.name == "SUPPORT":
            self._move_toward(self._support_point())
        elif action.name == "DEFEND":
            if ball.owner is None and self.is_closest_to_ball():
                self._move_toward(tuple(ball.pos))
            else:
                self._move_toward(self._defensive_point())
        elif action.name == "RETURN_HOME":
            self._move_toward(self.home_pos)
        elif action.name == "HOLD_SHAPE":
            self._move_toward(self.role_position())
        elif action.name == "RUN_INTO_SPACE":
            self._move_toward(self._support_point(forward=190.0))
        elif action.name == "RECEIVE_PASS":
            if action.target_pos is not None:
                self._move_toward(action.target_pos)
            else:
                pass_info = model.active_pass
                if pass_info is not None:
                    self._move_toward(pass_info.get("target_point", tuple(ball.pos)))
                else:
                    self._move_toward(tuple(ball.pos))
        elif action.name == "HOLD":
            self.move_target = self.pos
        else:  # pragma: no cover - garde-fou
            self._move_toward(tuple(ball.pos))

    # ============================================================== step
    def step(self) -> None:
        model = self.model
        cfg = model.cfg
        self.last_reward = 0.0
        self.last_rule = None
        self.prev_pos = tuple(self.pos)
        self.update_duel_state()
        if self.duel_state == "FALL":
            self.last_action = None
            self.last_module = "duel"
            self.last_reason = "au sol après un duel"
            return
        self.update_roam()
        if self.tackle_cooldown > 0:
            self.tackle_cooldown -= 1

        percept = self.perceive()
        self.revise_beliefs_from(percept)

        if cfg.use_communication:
            self.process_messages()
            self.maybe_communicate()
            if self.pass_confirmed_by is not None and not self.team_plan:
                self.build_team_plan()

        self.state = update_fsm_state(self)

        pass_info = model.active_pass
        incoming = (
            pass_info is not None
            and pass_info.get("intended_id") == self.unique_id
            and not self.has_ball
            and self.role != "GK"
            and model.ball.owner is None
        )

        if incoming:
            action = Action(
                "RECEIVE_PASS",
                target_pos=tuple(pass_info.get("target_point", model.ball.pos)),
            )
            module = "receive"
            self.last_reason = (
                f"réception d'une passe {pass_info.get('pass_type', 'short')}"
            )
        else:
            urgent = reactive_layer(self)
            if urgent is not None:
                action = urgent
                module = "reactive"
                self.last_reason = f"urgence réactive : {urgent.name}"
            elif cfg.use_bdi:
                self.desires = self.generate_desires()
                previous_intention = self.intention
                self.intention = self.select_intention()
                if previous_intention != self.intention:
                    self.current_plan = []
                    self.plan_computed_for = None

                if cfg.use_planning:
                    if self.plan_invalid_or_missing():
                        if (
                            self.plan_computed_for == self.intention
                            and self.current_plan
                        ):
                            model.stats["replans"] += 1
                        self.current_plan = self.plan_for(self.intention)
                        model.stats["plans_created"] += 1
                    action = self.action_from_plan()
                    module = "planning"
                    self.last_reason = (
                        f"intention {self.intention} ; plan {self.current_plan}"
                    )
                else:
                    action = self.action_for_intention()
                    module = "bdi"
                    self.last_reason = f"intention {self.intention}"
            else:
                action, self.last_rule = production_decision(self)
                module = "rules" if self.last_rule else "fsm"
                if action.name == "HOLD":
                    action = fsm_action(self)
                    module = "fsm"
                self.last_reason = (
                    f"règle {self.last_rule}" if self.last_rule else "automate"
                )

        if self.role == "GK":
            action = goalkeeper.decide(self)
            module = "goalkeeper"
            self.last_reason = f"gardien {self.gk_state}"

        if (
            cfg.mode == "hybrid"
            and module != "reactive"
            and self.role != "GK"
            and self.has_ball
            and self.learner is not None
        ):
            action = self.choose_q_action(action)
            module = "q-learning"
            self.last_reason = (
                f"Q{self.rl_state()} -> {action.name} "
                f"(epsilon={self.learner.epsilon:.2f})"
            )

        self.last_rl_state = self.rl_state()
        self.last_action_name = action.name
        self.last_action_tick = self.model.match_tick
        self.execute(action)

        # Consomme la tête de plan quand son effet est réellement obtenu.
        if cfg.use_planning and self.current_plan:
            head = self.current_plan[0]
            expected = PLAN_TO_ACTION.get(head)
            if expected == action.name:
                schema = ACTIONS_BY_NAME.get(head)
                immediate = action.name in ("PASS", "SHOOT", "RUN_INTO_SPACE")
                effect_reached = (
                    schema is not None
                    and schema.add_effects <= set(self.symbolic_state())
                )
                if immediate or effect_reached:
                    self.current_plan.pop(0)
                    model.stats["plan_actions"] += 1

        self.last_action = action
        self.last_module = module
        self.desires_history.append(list(self.desires))
        self.desires_history = self.desires_history[-10:]
        model.record_trace(self, action, module)

    # ============================================================== reset
    def on_reset(self) -> None:
        self.desires = []
        self.intention = None
        self.intention_start_score = self.model.score[self.team]
        self.current_plan = []
        self.plan_computed_for = None
        self.team_plan = []
        self.inbox.clear()
        self.pending_requests.clear()
        self.proposals.clear()
        self.pass_confirmed_by = None
        self.confirmed_for = None
        self.informed_marked = False
        self.last_request_tick = -999
        self.team_plan = []
        self.recent_pass_targets = []
        self.recent_pass_types = []
        self.last_action = None
        self.last_module = ""
        self.last_reason = ""
        self.last_reward = 0.0
        self.last_rl_state = None
        self.last_action_name = None
        self.last_action_tick = -999
        self.state = "CHASE"
        self.move_target = self.home_pos
        self.prev_pos = self.home_pos
        self.was_advanced = False
        self.protect_ticks = 0
        self.tackle_cooldown = 0
        self._tactical_tick = -1
        self._team_cache_tick = -1
        self._role_pos_cache = None
        self.gk_state = "READY"
        self.gk_timer = 0
        self.gk_recover = 0
        self.gk_hold = 0
        self.gk_anim_ticks = 0
        self.gk_save_type = ""
        self.gk_distribute_cooldown = 0
        self.gk_dive_dir = 0
        self.gk_dive_target: tuple[float, float] | None = None
        self.duel_state = "NONE"
        self.duel_timer = 0
        self.control_cooldown = 0
        self.feint_ticks = 0
        self.roam_offset = (0.0, 0.0)
        self.roam_target = (0.0, 0.0)
        self.velocity = (0.0, 0.0)
        self.heading = 0.0

    # ======================================================== explicabilité
    def explain_decision(self, action: Action, module: str) -> dict[str, Any]:
        q_value = None
        state = self.last_rl_state if self.last_rl_state is not None else self.rl_state()
        if self.learner is not None:
            q_value = self.learner.value(state, action.name)
        return {
            "tick": self.model.match_tick,
            "agent_id": self.unique_id,
            "team": self.team,
            "role": self.role,
            "state": self.state,
            "rl_state": list(state),
            "beliefs": self.beliefs.compact(),
            "desires": list(self.desires),
            "intention": self.intention,
            "plan": list(self.current_plan),
            "plan_computed_for": self.plan_computed_for,
            "team_plan": [
                {"actor": action.actor_id, "name": action.name, "tick": action.earliest_tick}
                for action in self.team_plan
            ],
            "action": action.name,
            "module": module,
            "q_value": q_value,
            "reward": self.last_reward,
            "reason": self.last_reason,
        }
