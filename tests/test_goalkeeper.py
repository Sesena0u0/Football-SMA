import math

import pytest

from conftest import player

from football_sma import goalkeeper
from football_sma.attributes import PlayerAttributes
from football_sma.behaviours import Action


def _red_gk(model):
    return player(model, "Red", "GK")


def test_goalkeeper_dives_on_shot(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    model.ball.owner = None
    model.ball.pos = (180.0, 250.0)
    model.ball.velocity = [-15.0, 0.0]
    model.ball.is_shot = True
    model.ball.shot_target = (0.0, 250.0)

    action = goalkeeper.decide(gk)
    assert action.name == "GK_DIVE"
    goalkeeper.execute(gk, action)
    assert gk.gk_state == "DIVE"


def test_goalkeeper_catches_shot(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    gk.attributes = PlayerAttributes(
        reflexes=100, handling=100, diving=100, gk_positioning=100
    )
    gk.gk_state = "DIVE"
    model.space.move_agent(gk, (12.0, 250.0))
    model.ball.owner = None
    model.ball.pos = (18.0, 250.0)
    model.ball.velocity = [-4.0, 0.0]
    model.ball.is_shot = True

    assert model._goalkeeper_intervention(18.0, 250.0)
    assert gk.has_ball
    assert model.stats["saves"] == 1


def test_goalkeeper_parry_releases_ball(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    model.ball.owner = None
    model.ball.pos = (18.0, 250.0)
    model.ball.velocity = [-20.0, 0.0]
    model.ball.is_shot = True
    model.gk_parry(gk)
    assert not gk.has_ball
    assert model.stats["parries"] == 1
    assert model.ball.velocity[0] > 0  # ballon repoussé vers l'extérieur


def test_goalkeeper_claim_sets_hold(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    model.ball.owner = None
    model.ball.pos = (15.0, 250.0)
    model.gk_claim(gk)
    assert gk.has_ball
    assert gk.gk_state == "HOLD"
    assert gk.gk_hold > 0


def test_goalkeeper_distributes_after_hold(factory):
    model = factory("bdi_plan", seed=0, max_ticks=40)
    gk = _red_gk(model)
    model.ball.owner = None
    model.ball.pos = (15.0, 250.0)
    model.gk_claim(gk)
    for _ in range(12):
        model.step()
    assert model.stats["passes_attempted"] >= 1
    assert gk.gk_distribute_cooldown > 0
    assert not gk.has_ball


def test_save_has_visible_animation(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    gk.attributes = PlayerAttributes(
        reflexes=100, handling=100, diving=100, gk_positioning=100
    )
    gk.gk_state = "DIVE"
    model.space.move_agent(gk, (12.0, 250.0))
    model.ball.owner = None
    model.ball.pos = (18.0, 250.0)
    model.ball.velocity = [-4.0, 0.0]
    model.ball.is_shot = True
    assert model._goalkeeper_intervention(18.0, 250.0)
    assert gk.gk_anim_ticks > 0
    assert gk.gk_save_type in ("catch", "parry")


def test_parry_direction_depends_on_contact_point(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    model.ball.owner = None
    model.ball.pos = (18.0, 275.0)  # ballon sous le gardien
    model.ball.velocity = [-18.0, 5.0]
    model.ball.is_shot = True
    model.gk_parry(gk)
    assert model.ball.velocity[0] > 0  # repoussé hors du but
    assert model.ball.velocity[1] > 0  # côté du point de contact
    assert gk.gk_anim_ticks > 0
    assert gk.gk_save_type == "parry"


def test_goalkeeper_recovery_prevents_immediate_action(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    gk.gk_state = "GET_UP"
    gk.gk_recover = 3
    action = goalkeeper.decide(gk)
    assert action.name == "GK_GET_UP"
    before = tuple(gk.pos)
    goalkeeper.execute(gk, action)
    assert gk.pos == pytest.approx(before)
    assert gk.gk_recover == 2


def test_goalkeeper_stays_near_goal(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    target = goalkeeper.goal_position(gk)
    assert 0.0 <= target[0] <= 60.0
    assert model.cfg.goal_top <= target[1] <= model.cfg.goal_bottom


def test_goalkeeper_covers_angle_without_following_ball_y(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    center = model.cfg.height / 2.0
    model.ball.owner = None
    model.ball.pos = (250.0, 80.0)
    model.ball.velocity = [0.0, 0.0]
    target = goalkeeper.goal_position(gk)
    assert abs(target[1] - center) < abs(80.0 - center)
    assert target[0] > 10.0  # il sort légèrement de sa ligne


def test_goalkeeper_depth_varies_with_distance(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    gk = _red_gk(model)
    model.ball.owner = None
    model.ball.pos = (120.0, 250.0)
    close = goalkeeper.goal_position(gk)
    model.ball.pos = (650.0, 250.0)
    far = goalkeeper.goal_position(gk)
    assert far[0] > close[0]


def test_receiver_runs_to_pass_target(factory):
    model = factory("bdi_plan", seed=0, max_ticks=30)
    receiver = player(model, "Red", "FWD")
    before = tuple(receiver.pos)
    target = (650.0, 200.0)
    receiver.execute(Action("RECEIVE_PASS", target_pos=target))
    assert math.dist(receiver.pos, target) < math.dist(before, target)
