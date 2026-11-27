import pytest

from conftest import player

from football_sma import kick
from football_sma.attributes import PlayerAttributes


def test_stronger_player_passes_faster(factory):
    model = factory("reactive")
    passer = player(model, "Red", "MID")
    passer.attributes = PlayerAttributes(strength=95, short_passing=90, technique=90)
    strong = kick.pass_speed(passer, 120.0, "short", model)

    passer.attributes = PlayerAttributes(strength=30, short_passing=40, technique=40)
    weak = kick.pass_speed(passer, 120.0, "short", model)
    assert strong > weak


def test_long_pass_is_faster_than_short(factory):
    model = factory("reactive")
    passer = player(model, "Red", "MID")
    short = kick.pass_speed(passer, 80.0, "short", model)
    long = kick.pass_speed(passer, 260.0, "long", model)
    assert long > short


def test_shot_power_uses_player_attribute(factory):
    model = factory("reactive")
    shooter = player(model, "Red", "FWD")
    shooter.attributes = PlayerAttributes(shot_power=95, technique=90, composure=90)
    powerful = kick.shot_speed(shooter, model)
    shooter.attributes = PlayerAttributes(shot_power=30, technique=30, composure=30)
    weak = kick.shot_speed(shooter, model)
    assert powerful > weak
    assert powerful <= model.cfg.ball_max_speed


def test_direction_error_is_bounded(factory):
    model = factory("reactive")
    passer = player(model, "Red", "MID")
    for _ in range(50):
        error = kick.direction_error(passer, "HIGH", "long", 300.0, model.prng)
        assert abs(error) < 0.25
