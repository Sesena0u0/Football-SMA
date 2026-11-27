"""Comportements réactifs (TP0 / TP1).

Trois mécanismes complémentaires, du plus simple au plus structuré :

1. **Automate** : quatre états CHASE / ATTACK / SUPPORT / DEFEND.
2. **Subsomption** : modules réactifs prioritaires qui inhibent la décision
   délibérative (éviter une collision, protéger le ballon, urgence défensive).
3. **Règles de production** : base de règles ``condition ⇒ action`` avec
   priorités et résolution de conflit.

Les fonctions prennent un ``PlayerAgent`` en argument pour rester testables et
éviter les imports circulaires.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:  # pragma: no cover
    from .agents import PlayerAgent


# --------------------------------------------------------------- action
@dataclass
class Action:
    name: str
    target_id: int | None = None
    target_pos: tuple[float, float] | None = None

    def __repr__(self) -> str:  # pragma: no cover
        return f"Action({self.name})"


CHASE = "CHASE"
ATTACK = "ATTACK"
SUPPORT = "SUPPORT"
DEFEND = "DEFEND"
FSM_STATES = (CHASE, ATTACK, SUPPORT, DEFEND)


# ------------------------------------------------------------------ TP0
def update_fsm_state(agent: "PlayerAgent") -> str:
    """Transitions de l'automate du TP0."""
    owner = agent.model.ball.owner
    if agent.has_ball:
        state = ATTACK
    elif owner is None:
        state = CHASE
    elif owner.team == agent.team:
        state = SUPPORT
    else:
        state = DEFEND

    # Le gardien ne monte pas chasser le ballon au milieu du terrain.
    if agent.role == "GK" and not agent.has_ball:
        state = SUPPORT if owner is not None and owner.team == agent.team else DEFEND
    return state


def fsm_action(agent: "PlayerAgent") -> Action:
    if agent.state == CHASE:
        return Action("CHASE")
    if agent.state == ATTACK:
        quality = agent.shot_quality()
        if quality.xg >= agent.model.cfg.min_shot_xg:
            return Action("SHOOT")
        return Action("DRIBBLE")
    if agent.state == SUPPORT:
        return Action("SUPPORT")
    return Action("DEFEND")


# --------------------------------------------------------------- TP1
def reactive_layer(agent: "PlayerAgent") -> Action | None:
    """Subsomption : retourne une action urgente ou None.

    Ordre de priorité (le premier module qui répond gagne) :
    1. urgence défensive devant son but ;
    2. protéger le ballon sous forte pression ;
    3. éviter une collision.
    """
    model = agent.model
    ball = model.ball

    # 1. Urgence devant le but : ballon libre ou adversaire très proche.
    if agent.role == "GK":
        far_from_goal = abs(ball.pos[0] - agent.own_goal[0]) + abs(
            ball.pos[1] - agent.own_goal[1]
        )
        if far_from_goal < 190 and (ball.owner is None or ball.owner.team != agent.team):
            return Action("INTERCEPT")

    if (
        ball.owner is not None
        and ball.owner.team != agent.team
        and agent.goal_distance > 0
        and abs(ball.pos[0] - agent.own_goal[0]) < 170
        and agent.is_closest_to_ball()
    ):
        return Action("INTERCEPT")

    # 2. Protéger le ballon sous pression quand aucune passe n'est ouverte
    #    ou quand l'adversaire est collé au porteur.
    if agent.has_ball and agent.pressure == "HIGH":
        mate = agent.best_mate()
        opponent, distance = model.nearest_player(
            agent.pos, team=agent.opponent_team, exclude=agent
        )
        if mate is None or not agent.best_mate_free() or distance < 18.0:
            agent.protect_ticks += 1
            if agent.protect_ticks <= 12:
                return Action("PROTECT_BALL")
        else:
            agent.protect_ticks = 0
    else:
        agent.protect_ticks = 0

    # 3. Éviter une collision imminente (hors porteur, qui doit pouvoir percer).
    if not agent.has_ball:
        other, distance = model.nearest_player(agent.pos, exclude=agent)
        if other is not None and distance < 2.0 * agent.radius:
            return Action("AVOID_COLLISION")

    return None


# ------------------------------------------------------- règles de production
RuleCondition = Callable[["PlayerAgent"], bool]
RuleFactory = Callable[["PlayerAgent"], Action]


def _shoot_if_good(agent: "PlayerAgent") -> bool:
    if not agent.has_ball:
        return False
    quality = agent.shot_quality()
    urgency = float(getattr(agent.model, "attack_urgency", 0.0))
    threshold = agent.model.cfg.min_shot_xg * (0.78 if urgency > 0.65 else 1.0)
    if quality.xg >= threshold and quality.defenders_in_cone <= 2:
        return True
    # Tir de près malgré un défenseur : acceptable dans la surface.
    return (
        quality.distance < 190.0
        and quality.defenders_in_cone <= 1
        and quality.xg >= max(0.05, threshold * 0.5)
    )


def _pass_if_pressed(agent: "PlayerAgent") -> bool:
    if not (agent.has_ball and agent.pressure == "HIGH"):
        return False
    option = agent.best_pass_option()
    return option is not None and option.safe and option.score >= 0.38


def _pass_if_better(agent: "PlayerAgent") -> bool:
    if not agent.has_ball:
        return False
    option = agent.best_pass_option()
    if option is None or option.score < agent.model.cfg.min_pass_score:
        return False
    # Une passe doit progresser ou créer une vraie menace.
    if option.progress < 0.01 and option.receiver_shot_quality < 0.10:
        return False
    shot = agent.shot_quality()
    return option.score >= 0.66 and option.score > shot.xg * 2.2


def _gk_clear(agent: "PlayerAgent") -> bool:
    return agent.role == "GK" and agent.has_ball


def _dribble_forward(agent: "PlayerAgent") -> bool:
    return agent.has_ball


def _feint_if_blocked(agent: "PlayerAgent") -> bool:
    return agent.should_feint()


def _chase_loose(agent: "PlayerAgent") -> bool:
    return agent.model.ball.owner is None and agent.is_chaser()


def _support_teammate(agent: "PlayerAgent") -> bool:
    owner = agent.model.ball.owner
    return owner is not None and owner.team == agent.team and owner is not agent


def _defend_against_opponent(agent: "PlayerAgent") -> bool:
    owner = agent.model.ball.owner
    if owner is None or owner.team == agent.team:
        return False
    return agent.role in ("GK", "DEF") or agent.is_pressing()


def _maintain_shape(agent: "PlayerAgent") -> bool:
    if agent.has_ball:
        return False
    owner = agent.model.ball.owner
    if owner is None:
        return not agent.is_chaser()
    if owner.team == agent.team:
        return False
    return agent.role not in ("GK", "DEF") and not agent.is_pressing()


# (nom, condition, fabrique d'action, priorité)
RULES: tuple[tuple[str, RuleCondition, RuleFactory, int], ...] = (
    ("gk_clear", _gk_clear, lambda a: Action("PASS"), 98),
    ("shoot_if_good", _shoot_if_good, lambda a: Action("SHOOT"), 100),
    ("pass_if_better", _pass_if_better, lambda a: Action("PASS"), 92),
    ("pass_if_pressed", _pass_if_pressed, lambda a: Action("PASS"), 84),
    ("dribble_forward", _dribble_forward, lambda a: Action("DRIBBLE"), 70),
    ("feint_if_blocked", _feint_if_blocked, lambda a: Action("FEINT"), 76),
    ("chase_loose_ball", _chase_loose, lambda a: Action("CHASE"), 60),
    ("defend_opponent", _defend_against_opponent, lambda a: Action("DEFEND"), 55),
    ("support_teammate", _support_teammate, lambda a: Action("SUPPORT"), 50),
    ("maintain_shape", _maintain_shape, lambda a: Action("HOLD_SHAPE"), 45),
    ("hold_position", lambda a: True, lambda a: Action("HOLD"), 0),
)


def production_decision(agent: "PlayerAgent") -> tuple[Action, str | None]:
    """Applique les règles applicables et retient la priorité maximale."""
    applicable: list[tuple[int, str, RuleFactory]] = []
    for name, condition, factory, priority in RULES:
        if condition(agent):
            applicable.append((priority, name, factory))

    if not applicable:
        return Action("HOLD"), None

    _priority, name, factory = max(applicable, key=lambda item: item[0])
    return factory(agent), name
