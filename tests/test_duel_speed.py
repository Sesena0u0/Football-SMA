from conftest import player

from football_sma import duels


def test_loose_ball_speed_is_bounded_and_lower(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    defender = player(model, "Blue", "DEF")
    carrier.velocity = (2.0, 0.0)
    defender.velocity = (3.0, 0.0)
    speed = duels._loose_speed(model, edge=30.0, carrier=carrier, defender=defender, closing=4.0)
    assert model.cfg.loose_speed_min <= speed <= model.cfg.loose_speed_max
    assert speed <= 9.0


def test_loose_ball_speed_depends_on_charge(factory):
    model = factory("bdi_plan")
    carrier = player(model, "Red", "MID")
    defender = player(model, "Blue", "DEF")
    model.prng.uniform = lambda a, b: 0.0  # type: ignore[method-assign]
    slow = duels._loose_speed(model, 20.0, carrier, defender, 0.5)
    fast = duels._loose_speed(model, 20.0, carrier, defender, 6.0)
    assert fast > slow


def test_loose_ball_speed_can_be_configured(factory):
    model = factory("bdi_plan", loose_speed_max=5.0)
    carrier = player(model, "Red", "MID")
    defender = player(model, "Blue", "DEF")
    carrier.velocity = (3.0, 0.0)
    defender.velocity = (4.0, 0.0)
    speed = duels._loose_speed(model, 40.0, carrier, defender, 8.0)
    assert speed <= 5.0
