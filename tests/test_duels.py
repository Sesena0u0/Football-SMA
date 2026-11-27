from conftest import player

from football_sma.attributes import PlayerAttributes


def test_carrier_is_slower_than_runner(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "FWD")
    model.ball.owner = None
    free_speed = carrier.movement_speed()
    model.ball.attach_to(carrier)
    assert carrier.movement_speed() < free_speed
    carrier.protect_ticks = 1
    assert carrier.movement_speed() < free_speed * 0.9


def test_stumble_and_fall_reduce_movement(factory):
    model = factory("bdi_plan")
    player_agent = player(model, "Red", "MID")
    player_agent.duel_state = "STUMBLE"
    player_agent.duel_timer = 5
    assert player_agent.movement_speed() < player_agent.speed
    player_agent.duel_state = "FALL"
    assert player_agent.movement_speed() == 0.0


def test_loose_ball_lock_prevents_instant_capture(factory):
    model = factory("bdi_plan")
    receiver = player(model, "Red", "FWD")
    model.ball.owner = None
    model.ball.loose_lock = 3
    model.space.move_agent(model.ball, receiver.pos)
    model._capture(receiver)
    assert model.ball.owner is None


def test_control_cooldown_prevents_instant_capture(factory):
    model = factory("bdi_plan")
    receiver = player(model, "Red", "FWD")
    receiver.control_cooldown = 3
    model.ball.owner = None
    model.space.move_agent(model.ball, receiver.pos)
    model._capture(receiver)
    assert model.ball.owner is None


def test_duel_does_not_attach_ball_to_tackler(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    tackler = player(model, "Blue", "DEF")
    carrier.attributes = PlayerAttributes(
        strength=20, balance=20, dribbling=20, ball_control=20
    )
    tackler.attributes = PlayerAttributes(
        strength=95, balance=90, tackling=95, aggression=90
    )
    model.space.move_agent(carrier, (400.0, 250.0))
    model.space.move_agent(tackler, (414.0, 250.0))
    model.ball.attach_to(carrier)
    # Force des valeurs favorables au défenseur pour tester le chemin « tacle ».
    model.prng.uniform = lambda a, b: b  # type: ignore[method-assign]
    model._resolve_tackles()
    assert model.stats["duels"] == 1
    assert model.ball.owner is not tackler
    assert model.ball.loose_lock > 0
    assert model.ball.last_touch is tackler
    assert carrier.duel_state in ("STUMBLE", "FALL")
