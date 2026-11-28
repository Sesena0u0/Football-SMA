"""Realistic movement: acceleration, deceleration and limited rotation.

A player does not instantly switch from one direction to the opposite one. They have a
speed, direction, acceleration and agility. The controller
calculates a desired direction, then gradually turns and accelerates the current
gradually.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from .agents import PlayerAgent


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _wrap_angle(angle: float) -> float:
    while angle > math.pi:
        angle -= 2.0 * math.pi
    while angle < -math.pi:
        angle += 2.0 * math.pi
    return angle


def steer(agent: "PlayerAgent", target: tuple[float, float]) -> float:
    """Updates the speed and moves the agent. Returns the distance travelled."""
    cfg = agent.model.cfg
    dx = target[0] - agent.pos[0]
    dy = target[1] - agent.pos[1]
    distance = math.hypot(dx, dy)
    if distance < 1e-5:
        agent.velocity = (0.0, 0.0)
        return 0.0

    max_speed = agent.movement_speed()
    if max_speed <= 0.0:
        agent.velocity = (0.0, 0.0)
        return 0.0

    # Arrival: We slow down before the target point.
    arrival = 28.0
    desired_speed = max_speed * min(1.0, distance / arrival)

    desired_angle = math.atan2(dy, dx)
    vx, vy = agent.velocity
    current_speed = math.hypot(vx, vy)

    agility = agent.attributes.agility / 100.0
    max_turn = math.radians(8.0 + 25.0 * agility)
    if agent.has_ball:
        max_turn *= 0.82
    acceleration = 0.14 + 0.20 * (agent.attributes.acceleration / 100.0)
    if agent.has_ball:
        acceleration *= 0.88

    if current_speed > 0.05:
        current_angle = math.atan2(vy, vx)
        delta_angle = _wrap_angle(desired_angle - current_angle)
        if abs(delta_angle) > max_turn:
            desired_angle = current_angle + math.copysign(max_turn, delta_angle)
            # A tight turn costs you speed.
            desired_speed *= 0.82

    desired_vx = math.cos(desired_angle) * desired_speed
    desired_vy = math.sin(desired_angle) * desired_speed
    new_vx = vx + (desired_vx - vx) * acceleration
    new_vy = vy + (desired_vy - vy) * acceleration

    # Speed Limit.
    new_speed = math.hypot(new_vx, new_vy)
    if new_speed > max_speed:
        new_vx = new_vx / new_speed * max_speed
        new_vy = new_vy / new_speed * max_speed

    agent.velocity = (new_vx, new_vy)
    if new_speed > 0.02:
        agent.heading = math.atan2(new_vy, new_vx)

    nx = agent.pos[0] + new_vx
    ny = agent.pos[1] + new_vy
    clamped_x = _clamp(nx, agent.radius, cfg.width - agent.radius)
    clamped_y = _clamp(ny, agent.radius, cfg.height - agent.radius)
    if clamped_x != nx:
        agent.velocity = (0.0, agent.velocity[1])
    if clamped_y != ny:
        agent.velocity = (agent.velocity[0], 0.0)
    agent.model.space.move_agent(agent, (clamped_x, clamped_y))
    return math.hypot(clamped_x - (nx - new_vx), clamped_y - (ny - new_vy))


def stop(agent: "PlayerAgent") -> None:
    agent.velocity = (0.0, 0.0)
