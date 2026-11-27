import math

from conftest import player

from football_sma import movement


def test_player_does_not_reverse_instantly(factory):
    model = factory("bdi_plan")
    agent = player(model, "Red", "MID")
    model.ball.owner = None
    model.space.move_agent(agent, (400.0, 250.0))
    agent.velocity = (2.0, 0.0)

    movement.steer(agent, (300.0, 250.0))
    assert agent.velocity[0] > 0.0  # il commence à tourner, sans téléportation

    for _ in range(30):
        movement.steer(agent, (300.0, 250.0))
    assert agent.velocity[0] < 0.0
    assert agent.pos[0] < 400.0


def test_acceleration_is_progressive(factory):
    model = factory("bdi_plan")
    agent = player(model, "Red", "MID")
    model.ball.owner = None
    model.space.move_agent(agent, (100.0, 250.0))
    agent.velocity = (0.0, 0.0)

    movement.steer(agent, (700.0, 250.0))
    first_speed = math.hypot(*agent.velocity)
    assert 0.0 < first_speed < agent.speed

    for _ in range(20):
        movement.steer(agent, (700.0, 250.0))
    later_speed = math.hypot(*agent.velocity)
    assert later_speed > first_speed
    assert later_speed <= agent.speed + 1e-6


def test_carrier_turns_slower_than_free_player(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    free = player(model, "Red", "FWD")
    model.space.move_agent(carrier, (300.0, 250.0))
    model.space.move_agent(free, (300.0, 250.0))
    model.ball.attach_to(carrier)
    carrier.velocity = (2.0, 0.0)
    free.velocity = (2.0, 0.0)

    movement.steer(carrier, (100.0, 250.0))
    movement.steer(free, (100.0, 250.0))
    # Le porteur tourne moins vite : son angle est plus proche de 0.
    assert abs(carrier.heading) < abs(free.heading)
