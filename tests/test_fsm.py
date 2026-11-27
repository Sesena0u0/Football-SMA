from football_sma.behaviours import (
    CHASE,
    DEFEND,
    SUPPORT,
    ATTACK,
    update_fsm_state,
)

from conftest import player


def test_fsm_transitions(factory):
    model = factory("reactive")
    red_mid = player(model, "Red", "MID")
    red_def = player(model, "Red", "DEF")
    blue_mid = player(model, "Blue", "MID")

    model.ball.owner = None
    assert update_fsm_state(red_mid) == CHASE

    model.ball.owner = red_mid
    assert update_fsm_state(red_mid) == ATTACK

    model.ball.owner = red_def
    assert update_fsm_state(red_mid) == SUPPORT

    model.ball.owner = blue_mid
    assert update_fsm_state(red_mid) == DEFEND


def test_goalkeeper_stays_defensive(factory):
    model = factory("reactive")
    red_gk = player(model, "Red", "GK")
    blue_mid = player(model, "Blue", "MID")
    model.ball.owner = blue_mid
    assert update_fsm_state(red_gk) == DEFEND
