"""Intelligence du gardien : position, sortie, prise à la main, plongeon.

Le gardien possède un petit état interne :

- ``READY`` : debout, il se replace ;
- ``DIVE`` : il plonge, sa zone de couverture devient un rectangle plus long ;
- ``GET_UP`` : il se relève, il ne peut plus bouger pendant quelques ticks ;
- ``HOLD`` : il a le ballon à la main et prépare la relance.

La décision dépend de la trajectoire du ballon, de sa distance, des attributs
``reflexes``, ``handling``, ``diving`` et ``gk_positioning``.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from .behaviours import Action

if TYPE_CHECKING:  # pragma: no cover
    from .agents import PlayerAgent


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def own_goal(agent: "PlayerAgent") -> tuple[float, float]:
    cfg = agent.model.cfg
    return (cfg.own_goal_x(agent.team), cfg.height / 2.0)


def predicted_crossing(agent: "PlayerAgent") -> tuple[float, float, float] | None:
    """Point et temps d'arrivée estimés sur la ligne de but."""
    ball = agent.model.ball
    goal_x = own_goal(agent)[0]
    vx, vy = ball.velocity
    if abs(vx) < 0.2:
        return None
    time = (goal_x - ball.pos[0]) / vx
    if time <= 0 or time > 40:
        return None
    y = ball.pos[1] + vy * time
    return (goal_x, y, time)


def _projected_threat(agent: "PlayerAgent", ticks: float = 4.0) -> tuple[float, float]:
    """Point d'attaque anticipé : ballon ou porteur dans quelques ticks."""
    model = agent.model
    ball = model.ball
    cfg = model.cfg
    x, y = ball.pos
    if ball.owner is not None and ball.owner.team != agent.team:
        owner = ball.owner
        vx = owner.pos[0] - owner.prev_pos[0]
        vy = owner.pos[1] - owner.prev_pos[1]
        x += vx * ticks
        y += vy * ticks
    elif ball.owner is None:
        x += ball.velocity[0] * ticks * 0.55
        y += ball.velocity[1] * ticks * 0.55
    return (
        _clamp(x, agent.radius, cfg.width - agent.radius),
        _clamp(y, agent.radius, cfg.height - agent.radius),
    )


def goal_position(agent: "PlayerAgent") -> tuple[float, float]:
    """Placement en arc : couvre l'angle, sans suivre bêtement le y du ballon."""
    cfg = agent.model.cfg
    goal_x = cfg.own_goal_x(agent.team)
    center_y = cfg.height / 2.0
    threat = _projected_threat(agent)
    distance = math.hypot(threat[0] - goal_x, threat[1] - center_y)

    # Plus le danger est loin, plus le gardien sort un peu (sweeper), mais
    # jamais très loin de sa ligne. Le déplacement décrit donc un arc.
    depth = _clamp(distance * 0.11, 8.0, 38.0)
    x = goal_x + agent.attack_sign * depth

    # Le gardien se place sur la bissectrice de l'angle ballon-but : il se
    # décale vers le ballon, mais beaucoup moins que le y brut du ballon.
    shift = 0.0
    if distance > 1.0:
        shift = (depth / distance) * 1.15
    shift = min(0.18, shift)
    y = center_y + (threat[1] - center_y) * shift

    return (
        _clamp(x, agent.radius, cfg.width - agent.radius),
        _clamp(y, cfg.goal_top + 10.0, cfg.goal_bottom - 10.0),
    )


def in_own_box(agent: "PlayerAgent", position: tuple[float, float] | None = None) -> bool:
    cfg = agent.model.cfg
    px, py = position or agent.pos
    goal_x = cfg.own_goal_x(agent.team)
    box_w = cfg.width * cfg.gk_hand_area_width_factor
    box_h = cfg.height * cfg.gk_hand_area_height_factor
    return abs(px - goal_x) <= box_w and (
        cfg.height / 2.0 - box_h / 2.0
        <= py
        <= cfg.height / 2.0 + box_h / 2.0
    )


def update_timers(agent: "PlayerAgent") -> None:
    if agent.gk_anim_ticks > 0:
        agent.gk_anim_ticks -= 1
    if agent.gk_distribute_cooldown > 0:
        agent.gk_distribute_cooldown -= 1
    if agent.gk_state == "DIVE":
        agent.gk_timer -= 1
        if agent.gk_timer <= 0:
            agent.gk_state = "GET_UP"
            agent.gk_recover = 9
    elif agent.gk_state == "GET_UP":
        agent.gk_recover -= 1
        if agent.gk_recover <= 0:
            agent.gk_state = "READY"
    elif agent.gk_state == "HOLD":
        if agent.gk_hold > 0:
            agent.gk_hold -= 1


def decide(agent: "PlayerAgent") -> Action:
    model = agent.model
    ball = model.ball
    update_timers(agent)

    if agent.gk_state == "GET_UP":
        return Action("GK_GET_UP")

    # Pendant le plongeon, la direction est verrouillée : on ne peut pas
    # changer de trajectoire en l'air.
    if agent.gk_state == "DIVE":
        if not ball.is_shot and agent.gk_timer <= 0:
            return Action("GK_GET_UP")
        return Action("GK_DIVE", target_pos=agent.gk_dive_target)

    if agent.gk_distribute_cooldown > 0 and not ball.is_shot:
        return Action("GK_POSITION")

    if agent.has_ball:
        if agent.gk_state != "HOLD":
            agent.gk_state = "HOLD"
            agent.gk_hold = 6
            return Action("GK_HOLD")
        if agent.gk_hold > 0:
            return Action("GK_HOLD")
        return Action("GK_DISTRIBUTE")

    if agent.gk_state == "DIVE" and not ball.is_shot:
        return Action("GK_GET_UP")

    # Un tir arrive : plonger si la trajectoire est atteignable.
    distance_ball = math.hypot(ball.pos[0] - agent.pos[0], ball.pos[1] - agent.pos[1])
    opponent_owner = ball.owner is not None and ball.owner.team != agent.team

    # 1-contre-1 dans la surface : le gardien peut sortir pour fermer l'angle.
    if (
        opponent_owner
        and in_own_box(agent, ball.pos)
        and distance_ball <= agent.model.cfg.gk_rush_distance
    ):
        return Action("GK_RUSH" if distance_ball > 30.0 else "GK_CATCH")

    if ball.is_shot and ball.owner is None:
        crossing = predicted_crossing(agent)
        if crossing is not None:
            _gx, target_y, time = crossing
            distance_to_target = math.hypot(target_y - agent.pos[1], 0.0)
            reach = 58.0 + 42.0 * (agent.attributes.diving / 100.0)
            if time <= 22.0 and distance_to_target <= reach:
                return Action(
                    "GK_DIVE",
                    target_pos=(agent.model.cfg.own_goal_x(agent.team), target_y),
                )
    # Ballon libre dans la surface ou qui revient vers le but : le gardien
    # doit sortir pour le capter, pas reculer.
    if ball.owner is None:
        in_box = in_own_box(agent, ball.pos)
        goalward = ball.velocity[0] * (-agent.attack_sign) > 0.0
        if in_box or (goalward and distance_ball <= 180.0):
            if distance_ball <= 32.0:
                return Action("GK_CATCH")
            return Action("GK_RUSH")

    if in_own_box(agent, ball.pos) and (ball.owner is None or opponent_owner):
        if distance_ball <= 30.0:
            return Action("GK_CATCH")
        if distance_ball <= agent.model.cfg.gk_rush_distance:
            return Action("GK_ADVANCE")

    return Action("GK_POSITION")


def execute(agent: "PlayerAgent", action: Action) -> None:
    model = agent.model
    ball = model.ball
    cfg = model.cfg

    if action.name == "GK_POSITION":
        agent._move_toward(goal_position(agent))
    elif action.name == "GK_ADVANCE":
        target = (
            _clamp(ball.pos[0], agent.radius, cfg.width - agent.radius),
            _clamp(ball.pos[1], agent.radius, cfg.height - agent.radius),
        )
        agent._move_toward(target)
        if (
            math.hypot(ball.pos[0] - agent.pos[0], ball.pos[1] - agent.pos[1]) <= 26.0
            and (ball.owner is None or ball.owner.team != agent.team)
        ):
            model.gk_claim(agent)
    elif action.name == "GK_RUSH":
        target = (ball.pos[0], ball.pos[1])
        agent._move_toward(target)
        # Le gardien n'utilise les mains que dans sa surface ; sinon, blocage.
        if (
            math.hypot(ball.pos[0] - agent.pos[0], ball.pos[1] - agent.pos[1]) <= 28.0
            and (ball.owner is None or ball.owner.team != agent.team)
        ):
            if in_own_box(agent, ball.pos):
                model.gk_claim(agent)
            else:
                model.gk_block(agent)
    elif action.name == "GK_CATCH":
        if (
            math.hypot(ball.pos[0] - agent.pos[0], ball.pos[1] - agent.pos[1]) <= 32.0
            and (ball.owner is None or ball.owner.team != agent.team)
        ):
            model.gk_claim(agent)
        else:
            agent._move_toward(goal_position(agent))
    elif action.name == "GK_DIVE":
        target = action.target_pos or agent.gk_dive_target or goal_position(agent)
        if agent.gk_state != "DIVE":
            agent.gk_state = "DIVE"
            agent.gk_timer = 9
            agent.gk_recover = 30
            agent.gk_dive_target = target
            agent.gk_dive_dir = (
                1
                if target[1] > agent.pos[1] + 6.0
                else -1
                if target[1] < agent.pos[1] - 6.0
                else 0
            )
        else:
            target = agent.gk_dive_target or target
        # Un plongeon est nettement plus rapide qu'une marche, mais la
        # trajectoire ne change plus après l'impulsion.
        dx = target[0] - agent.pos[0]
        dy = target[1] - agent.pos[1]
        distance = math.hypot(dx, dy) or 1.0
        step = min(agent.speed * agent.model.cfg.gk_dive_speed_factor, distance)
        agent.model.space.move_agent(
            agent,
            agent._clamp(
                (agent.pos[0] + dx / distance * step, agent.pos[1] + dy / distance * step)
            ),
        )
        if agent.gk_timer <= 0:
            agent.gk_state = "GET_UP"
            agent.gk_recover = 30
    elif action.name == "GK_HOLD":
        if agent.has_ball:
            model.ball.owner = agent
            agent.gk_state = "HOLD"
    elif action.name == "GK_DISTRIBUTE":
        option = agent.best_pass_option()
        if option is not None and option.distance >= 160.0:
            model.pass_ball(
                agent,
                option.receiver,
                pass_type="long",
                target_point=None,
            )
        else:
            # Dégagement long vers le joueur le plus avancé.
            target = max(
                (p for p in model.team_players[agent.team] if p is not agent),
                key=lambda p: p.progress,
                default=None,
            )
            if target is not None:
                model.pass_ball(agent, target, pass_type="long")
        agent.gk_state = "READY"
        agent.gk_hold = 0
        agent.gk_distribute_cooldown = 18
        agent.gk_distribute_cooldown = 12
    elif action.name == "GK_GET_UP":
        # Le décompte est déjà géré par decide() pour ce tick.
        return
