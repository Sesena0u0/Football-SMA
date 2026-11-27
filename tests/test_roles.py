from conftest import player

from football_sma import tactics
from football_sma.behaviours import production_decision
from football_sma.config import SimConfig
from football_sma.model import SoccerModel


def _progress(model, team, x):
    own = model.cfg.own_goal_x(team)
    opp = model.cfg.opponent_goal_x(team)
    return (x - own) / (opp - own)


def test_only_one_chaser_in_opponent_half(factory):
    model = factory("reactive")
    model.ball.owner = None
    model.space.move_agent(model.ball, (520.0, 250.0))
    chasers = tactics.chaser_ids(model, "Red")
    assert len(chasers) == 1
    chasers_blue = tactics.chaser_ids(model, "Blue")
    assert len(chasers_blue) == 1


def test_two_chasers_in_defensive_third(factory):
    model = factory("reactive")
    model.ball.owner = None
    model.space.move_agent(model.ball, (120.0, 250.0))
    assert len(tactics.chaser_ids(model, "Red")) == 2


def test_defender_stays_in_his_zone(factory):
    model = factory("reactive")
    red_def = player(model, "Red", "DEF")
    red_forward = player(model, "Red", "FWD")
    blue_mid = player(model, "Blue", "MID")

    # Attaque : le défenseur peut monter, mais pas au-delà du milieu.
    model.ball.attach_to(red_forward)
    attack_position = tactics.role_position(red_def)
    attack_progress = _progress(model, "Red", attack_position[0])
    assert attack_progress <= 0.47

    # Défense : il redescend dans son tiers.
    model.ball.attach_to(blue_mid)
    defense_position = tactics.role_position(red_def)
    defense_progress = _progress(model, "Red", defense_position[0])
    assert defense_progress <= 0.33
    assert defense_progress < attack_progress


def test_forward_stays_high_when_defending(factory):
    model = factory("reactive")
    red_forward = player(model, "Red", "FWD")
    blue_mid = player(model, "Blue", "MID")
    model.ball.attach_to(blue_mid)
    position = tactics.role_position(red_forward)
    assert _progress(model, "Red", position[0]) >= 0.40


def test_non_chasers_maintain_shape(factory):
    model = factory("reactive")
    red_def = player(model, "Red", "DEF")
    red_mid = player(model, "Red", "MID")
    red_forward = player(model, "Red", "FWD")
    model.ball.owner = None
    model.space.move_agent(model.ball, (405.0, 250.0))
    model.space.move_agent(red_def, (400.0, 250.0))
    model.space.move_agent(red_mid, (100.0, 100.0))
    model.space.move_agent(red_forward, (700.0, 400.0))

    assert red_def.is_chaser()
    assert "RECOVER_BALL" in red_def.generate_desires()
    assert not red_forward.is_chaser()
    assert "MAINTAIN_SHAPE" in red_forward.generate_desires()

    action, rule = production_decision(red_forward)
    assert action.name == "HOLD_SHAPE"
    assert rule == "maintain_shape"


def test_pressing_player_is_outfield(factory):
    model = factory("reactive")
    presser = tactics.pressing_player(model, "Red")
    assert presser is not None
    assert presser.role != "GK"


def test_off_ball_forward_stays_behind_last_defender():
    model = SoccerModel(SimConfig.from_json("config/11v11_grand.json"))
    forward = player(model, "Red", "FWD")
    mid = player(model, "Red", "MID")
    model.space.move_agent(mid, (800.0, 450.0))
    model.space.move_agent(forward, (1000.0, 300.0))
    model.ball.owner = mid
    for opponent in model.team_players["Blue"]:
        if opponent.role != "GK":
            model.space.move_agent(opponent, (1000.0, 450.0))
    target = tactics.role_position(forward)
    target_progress = (target[0] - 0.0) / model.cfg.width
    assert target_progress <= 0.63
    assert abs(target[1] - model.cfg.height / 2.0) < 150.0
