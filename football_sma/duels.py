"""Challenges and winning the ball back.

The ball is no longer teleported to the tackler's feet.  Contact triggers
a duel:

- strength / balance / tackling / aggressiveness / dribbling / stamina;
- angle of approach (a tackle from behind is less effective);
- push from both players;
- ball released with a speed and a time delay before it can be picked up;
- tripping or falling of the loser.

No fouls are implemented at the moment.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from .agents import PlayerAgent
    from .model import SoccerModel


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _closing_speed(defender: "PlayerAgent", carrier: "PlayerAgent") -> float:
    """Approximate speed of the defender's approach towards the ball carrier."""
    current = _distance(defender.pos, carrier.pos)
    previous = _distance(defender.prev_pos, carrier.pos)
    return previous - current


def _strength(agent: "PlayerAgent") -> float:
    attrs = agent.attributes
    stamina = getattr(agent, "stamina_factor", 1.0)
    return (
        0.30 * attrs.strength
        + 0.25 * attrs.balance
        + 0.20 * attrs.dribbling
        + 0.15 * attrs.ball_control
        + 0.10 * attrs.stamina * stamina
    )


def _defense(agent: "PlayerAgent") -> float:
    attrs = agent.attributes
    stamina = getattr(agent, "stamina_factor", 1.0)
    return (
        0.30 * attrs.strength
        + 0.30 * attrs.tackling
        + 0.15 * attrs.aggression
        + 0.15 * attrs.balance
        + 0.10 * attrs.stamina * stamina
    )


def _push_apart(
    model: "SoccerModel",
    carrier: "PlayerAgent",
    defender: "PlayerAgent",
    strength: float,
) -> None:
    dx = carrier.pos[0] - defender.pos[0]
    dy = carrier.pos[1] - defender.pos[1]
    distance = math.hypot(dx, dy) or 1.0
    push = 3.0 + min(8.0, strength * 0.08)
    carrier_pos = model._clamp_pos(
        carrier.pos[0] + dx / distance * push,
        carrier.pos[1] + dy / distance * push,
        carrier.radius,
    )
    defender_pos = model._clamp_pos(
        defender.pos[0] - dx / distance * push,
        defender.pos[1] - dy / distance * push,
        defender.radius,
    )
    model.space.move_agent(carrier, carrier_pos)
    model.space.move_agent(defender, defender_pos)


def _loose_ball(
    model: "SoccerModel",
    carrier: "PlayerAgent",
    defender: "PlayerAgent",
    direction: tuple[float, float],
    speed: float,
) -> None:
    ball = model.ball
    ball.owner = None
    ball.is_shot = False
    ball.shot_target = None
    ball.last_touch = defender
    ball.loose_lock = model.cfg.loose_ball_lock
    ball.kick_cooldown = max(ball.kick_cooldown, 1)
    norm = math.hypot(direction[0], direction[1]) or 1.0
    angle = model.prng.uniform(-0.45, 0.45)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    dx = direction[0] / norm
    dy = direction[1] / norm
    ball.velocity = [
        (dx * cos_a - dy * sin_a) * speed,
        (dx * sin_a + dy * cos_a) * speed,
    ]
    ball.loose_lock = model.cfg.loose_ball_lock
    model.last_owner = None


def _loose_speed(
    model: "SoccerModel",
    edge: float,
    carrier: "PlayerAgent",
    defender: "PlayerAgent",
    closing: float,
) -> float:
    """Speed of the released ball, dependent on contact and momentum."""
    cfg = model.cfg
    charge = max(0.0, closing)
    carrier_momentum = math.hypot(*carrier.velocity)
    defender_momentum = math.hypot(*defender.velocity)
    strength_gap = max(
        0.0, defender.attributes.strength - carrier.attributes.strength
    )
    speed = (
        cfg.loose_speed_base
        + cfg.loose_speed_edge_factor * max(0.0, edge)
        + cfg.loose_speed_charge_factor * charge
        + cfg.loose_speed_momentum_factor
        * (carrier_momentum + defender_momentum)
        + cfg.loose_speed_strength_factor * strength_gap
    )
    speed *= 1.0 + model.prng.uniform(
        -cfg.loose_speed_random, cfg.loose_speed_random
    )
    return _clamp(speed, cfg.loose_speed_min, cfg.loose_speed_max)


def _set_stumble(agent: "PlayerAgent", model: "SoccerModel", force: float) -> None:
    if force > 24.0:
        agent.duel_state = "FALL"
        agent.duel_timer = model.cfg.fall_ticks
        model.stats["falls"] += 1
    else:
        agent.duel_state = "STUMBLE"
        agent.duel_timer = model.cfg.stumble_ticks
        model.stats["stumbles"] += 1


def resolve_duels(model: "SoccerModel") -> None:
    """Resolves contact between the ball carrier and a nearby defender."""
    ball = model.ball
    carrier = ball.owner
    if carrier is None or carrier.role == "GK":
        return
    if carrier.duel_state in ("FALL", "STUMBLE"):
        return

    candidates: list[tuple[float, float, "PlayerAgent"]] = []
    for defender in model.players:
        if defender.team == carrier.team or defender.role == "GK":
            continue
        if defender.duel_state in ("FALL", "STUMBLE"):
            continue
        if defender.control_cooldown > 0 or defender.tackle_cooldown > 0:
            continue
        distance = _distance(defender.pos, carrier.pos)
        contact = carrier.radius + defender.radius + model.cfg.duel_contact_margin
        if distance > contact:
            continue
        closing = _closing_speed(defender, carrier)
        # A stationary defender can defend the ball; a defender who
        # Walking away does not provoke a duel.
        if closing < -0.8:
            continue
        candidates.append((distance, -closing, defender))

    if not candidates:
        return

    candidates.sort(key=lambda item: (item[0], item[1]))
    _distance_value, _closing_value, defender = candidates[0]

    attack = _strength(carrier)
    defense = _defense(defender)
    attack += min(6.0, math.hypot(*carrier.velocity) * 1.5)
    if carrier.feint_ticks > 0:
        attack += 8.0
    closing = max(0.0, _closing_speed(defender, carrier))
    defense += min(8.0, closing * 4.0)

    # Tackling from behind: less effective.
    behind = (defender.pos[0] - carrier.pos[0]) * carrier.attack_sign < 0.0
    if behind:
        defense -= 10.0

    edge = defense - attack + model.prng.uniform(-10.0, 10.0)
    model.stats["duels"] += 1
    _push_apart(model, carrier, defender, abs(edge))

    if edge >= 10.0:
        # The defender wins: free kick, no teleportation.
        direction = (
            defender.pos[0] - carrier.pos[0],
            defender.pos[1] - carrier.pos[1],
        )
        speed = _loose_speed(model, edge, carrier, defender, closing)
        _loose_ball(model, carrier, defender, direction, speed)
        _set_stumble(carrier, model, edge)
        carrier.control_cooldown = model.cfg.control_cooldown
        defender.control_cooldown = model.cfg.control_cooldown
        defender.tackle_cooldown = model.cfg.duel_cooldown
        model.stats["tackles"] += 1
        model.stats["duels_won"] += 1
        model.stats["ball_losses"] += 1
        model.add_reward(
            carrier,
            model.cfg.rewards["ball_loss"],
            state=carrier.last_rl_state,
            action=carrier.last_action_name,
        )
        model.add_reward(defender, model.cfg.rewards["tackle"], credit=False)
    elif edge <= -10.0:
        # The ball carrier resists: the defender is pushed back.
        _set_stumble(defender, model, abs(edge))
        defender.control_cooldown = model.cfg.control_cooldown
        defender.tackle_cooldown = model.cfg.duel_cooldown
        model.stats["duels_won"] += 1
    else:
        # Evenly matched duel: loose ball, both players are off balance.
        direction = (
            carrier.pos[0] - defender.pos[0],
            carrier.pos[1] - defender.pos[1],
        )
        _loose_ball(
            model,
            carrier,
            defender,
            direction,
            _loose_speed(model, abs(edge), carrier, defender, closing),
        )
        _set_stumble(carrier, model, 12.0)
        _set_stumble(defender, model, 12.0)
        carrier.control_cooldown = model.cfg.control_cooldown
        defender.control_cooldown = model.cfg.control_cooldown
        defender.tackle_cooldown = model.cfg.duel_cooldown
        model.stats["loose_balls"] += 1
