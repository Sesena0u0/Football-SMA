from conftest import player

from football_sma.attributes import PlayerAttributes


def test_ball_is_pushed_not_teleported(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    model.space.move_agent(carrier, (400.0, 250.0))
    carrier.velocity = (2.0, 0.0)
    carrier.heading = 0.0
    model.ball.owner = carrier
    model.ball.pos = (400.0, 250.0)
    model.ball.velocity = [0.0, 0.0]
    model.ball.touch_cooldown = 0

    before = tuple(model.ball.pos)
    model._update_ball_control(carrier)
    assert model.ball.pos == before  # pas de déplacement forcé
    assert abs(model.ball.velocity[0]) > 0.1


def test_ball_can_escape_if_carrier_is_too_far(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    carrier.pos = (400.0, 250.0)
    model.ball.owner = carrier
    model.ball.pos = (500.0, 250.0)
    model._update_ball_control(carrier)
    assert model.ball.owner is None
    assert model.stats["lost_control"] == 1


def test_capture_keeps_ball_position(factory):
    model = factory("bdi_plan")
    receiver = player(model, "Red", "FWD")
    receiver.attributes = PlayerAttributes(first_touch=100, composure=100)
    receiver.pos = (405.0, 250.0)
    receiver.control_cooldown = 0
    model.ball.owner = None
    model.ball.pos = (400.0, 250.0)
    model.ball.velocity = [0.0, 0.0]
    model.prng.random = lambda: 0.0  # type: ignore[method-assign]

    model._capture(receiver)
    assert model.ball.owner is receiver
    assert model.ball.pos == (400.0, 250.0)


def test_sharp_turn_does_not_keep_ball_glued(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    model.space.move_agent(carrier, (400.0, 250.0))
    carrier.velocity = (2.0, 0.0)
    carrier.heading = 0.0
    model.ball.owner = carrier
    model.ball.pos = (414.0, 250.0)
    model.ball.velocity = [0.0, 0.0]
    model.ball.touch_cooldown = 0

    # Le porteur repart dans l'autre sens : le ballon garde son inertie.
    carrier.velocity = (-2.0, 0.0)
    carrier.heading = 3.14159
    model._update_ball_control(carrier)
    assert model.ball.pos == (414.0, 250.0)
    assert model.ball.velocity[0] <= 1.0
