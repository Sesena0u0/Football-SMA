import math

from conftest import player

from football_sma import goalkeeper
from football_sma.behaviours import Action
from football_sma.config import SimConfig
from football_sma.model import SoccerModel


def _setup_carrier(model, x=700.0):
    carrier = player(model, "Red", "MID")
    model.space.move_agent(carrier, (x, 250.0))
    model.ball.owner = carrier
    model.ball.touch_cooldown = 0
    return carrier


def test_11v11_does_not_shoot_from_midfield():
    model = SoccerModel(SimConfig.from_json("config/11v11_grand.json"))
    carrier = player(model, "Red", "MID")
    model.space.move_agent(carrier, (800.0, 450.0))  # far from goal
    model.ball.owner = carrier
    model.ball.touch_cooldown = 0
    assert not carrier.should_shoot()


def test_11v11_shoots_close_to_goal():
    model = SoccerModel(SimConfig.from_json("config/11v11_grand.json"))
    carrier = player(model, "Red", "FWD")
    model.space.move_agent(carrier, (1500.0, 450.0))
    model.ball.owner = carrier
    model.ball.touch_cooldown = 0
    assert carrier.should_shoot()


def test_plan_shot_is_rejected_from_far():
    model = SoccerModel(SimConfig.from_json("config/11v11_grand.json"))
    carrier = player(model, "Red", "MID")
    model.space.move_agent(carrier, (800.0, 450.0))
    model.ball.owner = carrier
    model.ball.touch_cooldown = 0
    carrier.current_plan = ["SHOOT"]
    carrier.plan_computed_for = "SCORE"
    action = carrier.action_from_plan()
    assert action.name != "SHOOT"


def test_does_not_shoot_too_early(factory):
    model = factory("bdi_plan")
    carrier = _setup_carrier(model, x=400.0)
    # All defenders are far away: the player must be able to advance.
    for opponent in model.team_players["Blue"]:
        if opponent.role != "GK":
            model.space.move_agent(opponent, (100.0, 400.0))
    assert not carrier.should_shoot()


def test_shoots_when_close(factory):
    model = factory("bdi_plan")
    carrier = _setup_carrier(model, x=700.0)
    for opponent in model.team_players["Blue"]:
        if opponent.role != "GK":
            model.space.move_agent(opponent, (100.0, 400.0))
    assert carrier.should_shoot()


def test_rounds_keeper_when_keeper_is_out(factory):
    model = factory("bdi_plan")
    carrier = _setup_carrier(model, x=700.0)
    gk = next(p for p in model.team_players["Blue"] if p.role == "GK")
    model.space.move_agent(gk, (650.0, 250.0))
    for opponent in model.team_players["Blue"]:
        if opponent is not gk:
            model.space.move_agent(opponent, (100.0, 400.0))
    assert carrier.should_round_keeper()
    target = carrier.round_keeper_target()
    carrier.execute(Action("ROUND_KEEPER", target_pos=target))
    assert carrier.pos != (700.0, 250.0)


def test_goalkeeper_rushing_in_box(factory):
    model = factory("bdi_plan")
    gk = next(p for p in model.team_players["Red"] if p.role == "GK")
    attacker = player(model, "Blue", "MID")
    model.space.move_agent(attacker, (70.0, 250.0))
    model.ball.attach_to(attacker)
    model.space.move_agent(model.ball, (70.0, 250.0))
    action = goalkeeper.decide(gk)
    assert action.name in ("GK_RUSH", "GK_CATCH", "GK_ADVANCE")


def test_goalkeeper_does_not_handle_outside_box(factory):
    model = factory("bdi_plan")
    gk = next(p for p in model.team_players["Red"] if p.role == "GK")
    model.space.move_agent(gk, (250.0, 250.0))  # hors surface
    model.ball.owner = None
    model.ball.pos = (250.0, 250.0)
    model.gk_claim(gk)
    assert not gk.has_ball
    assert model.stats["gk_blocks"] >= 1


def test_goalkeeper_attacks_loose_ball_in_box(factory):
    model = factory("bdi_plan")
    gk = next(p for p in model.team_players["Red"] if p.role == "GK")
    model.space.move_agent(gk, (44.0, 250.0))
    model.ball.owner = None
    model.ball.pos = (80.0, 250.0)
    model.ball.velocity = [-2.0, 0.0]
    action = goalkeeper.decide(gk)
    assert action.name in ("GK_RUSH", "GK_CATCH")
    assert action.name != "GK_POSITION"


def test_goalkeeper_attacks_ball_rolling_toward_goal(factory):
    model = factory("bdi_plan")
    gk = next(p for p in model.team_players["Red"] if p.role == "GK")
    model.space.move_agent(gk, (44.0, 250.0))
    model.ball.owner = None
    model.ball.pos = (200.0, 250.0)
    model.ball.velocity = [-4.0, 0.0]
    action = goalkeeper.decide(gk)
    assert action.name in ("GK_RUSH", "GK_CATCH")


def test_goalkeeper_hands_inside_box(factory):
    model = factory("bdi_plan")
    gk = next(p for p in model.team_players["Red"] if p.role == "GK")
    model.space.move_agent(gk, (15.0, 250.0))
    model.ball.owner = None
    model.ball.pos = (15.0, 250.0)
    model.gk_claim(gk)
    assert gk.has_ball
