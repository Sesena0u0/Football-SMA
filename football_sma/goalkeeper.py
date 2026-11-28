"""Goalkeeper intelligence: positioning, coming off their line, catching, diving. The
guardian has a small internal state: - 'READY': standing up, he moves back into
position; - 'DIVE': It dives, and its coverage area becomes a longer rectangle; -
``GET_UP``: They get up, but can't move for a few ticks; - 'HOLD': He has the ball in
his hand and is preparing to restart play. The decision depends on the trajectory of the
ball, its distance, and its attributes ``reflexes``, ``handling``, ``diving`` and
``gk_positioning``.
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
    """Estimated point and time of arrival at the goal line."""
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
    """Anticipated point of attack: ball or ball carrier in a few ticks."""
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
    """Arc positioning: Covers the angle, without blindly following the ball's y-axis."""
    cfg = agent.model.cfg
    goal_x = cfg.own_goal_x(agent.team)
    center_y = cfg.height / 2.0
    threat = _projected_threat(agent)
    distance = math.hypot(threat[0] - goal_x, threat[1] - center_y)

    # The further away the danger is, the more the goalkeeper comes out a bit (sweeper), but
    # never very far from his line. The movement therefore describes an arc.
    depth = _clamp(distance * 0.11, 8.0, 38.0)
    x = goal_x + agent.attack_sign * depth

    # The goalkeeper positions themselves on the bisector of the ball-goal angle: they
    # shifts towards the balloon, but much less than the raw y of the balloon.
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

    # During the dive, the steering is locked: it is not possible to
    # change course in mid-air.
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

    # A shot is fired: dive if the trajectory is within range.
    distance_ball = math.hypot(ball.pos[0] - agent.pos[0], ball.pos[1] - agent.pos[1])
    opponent_owner = ball.owner is not None and ball.owner.team != agent.team

    # 1-on-1 in the box: The goalkeeper can come out to narrow the angle.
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
    # Loose ball in the penalty area or coming back towards the goal: the goalkeeper
    # must come out to catch it, not back off.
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
        # The goalkeeper only uses their hands in their area; otherwise, it's a block.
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
        # A dive is much faster than a walk, but the
        # trajectory no longer changes after the impulse.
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
            # Long clearance to the furthest forward player.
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
        # The count is already being managed by decide() for this tick.
        return
