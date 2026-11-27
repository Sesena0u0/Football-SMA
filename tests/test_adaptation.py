from conftest import player

from football_sma import tactics
from football_sma.agents import PlayerAgent


def test_pass_pattern_penalty_grows(factory):
    model = factory("bdi_plan")
    passer = player(model, "Red", "MID")
    target = player(model, "Red", "FWD")
    model.match_tick = 20
    for tick in (0, 8, 15):
        model.match_tick = tick
        model._record_pass_pattern(passer, target, "short")
    model.match_tick = 20
    penalty = model.pass_pattern_penalty(passer, target, "short")
    assert penalty >= 0.18


def test_attack_urgency_grows_without_shots(factory):
    model = factory("bdi_plan")
    model.last_shot_tick = 0
    model.match_tick = 0
    assert model.attack_urgency == 0.0
    model.match_tick = 150
    assert model.attack_urgency == 1.0
    model.last_shot_tick = 100
    assert 0.0 < model.attack_urgency < 1.0


def test_roam_offset_moves_players_slightly(factory):
    model = factory("bdi_plan")
    defender = player(model, "Red", "DEF")
    base = defender.role_position()
    for _ in range(200):
        defender.update_roam()
    moved = defender.role_position()
    assert abs(defender.roam_offset[0]) + abs(defender.roam_offset[1]) > 0.1
    assert base != moved


def test_pass_type_depends_on_distance(factory):
    model = factory("bdi_plan")
    passer = player(model, "Red", "MID")
    near = player(model, "Red", "DEF")
    far = player(model, "Red", "FWD")
    model.space.move_agent(passer, (400.0, 250.0))
    model.space.move_agent(near, (460.0, 250.0))
    model.space.move_agent(far, (720.0, 250.0))
    options = {option.receiver.unique_id: option for option in tactics.pass_options(model, passer)}
    assert options[near.unique_id].pass_type in ("short", "sideways")
    assert options[far.unique_id].pass_type in ("long", "through", "cross")
