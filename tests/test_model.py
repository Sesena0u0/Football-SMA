import pytest

from football_sma.config import SimConfig
from football_sma.model import SoccerModel


def test_roster_and_kickoff(factory):
    model = factory()
    assert len(model.players) == 10
    assert sum(1 for p in model.players if p.role == "GK") == 2
    assert model.ball.owner is not None
    assert model.ball.owner.team == "Red"
    assert model.ball.owner.role == "MID"


def test_goal_is_detected(factory):
    model = factory()
    cfg = model.cfg
    scorer = next(p for p in model.team_players["Red"] if p.role == "FWD")
    model.ball.owner = None
    model.ball.last_touch = scorer
    model.ball.last_kick_context = (scorer.last_rl_state, "SHOOT")
    model.ball.pos = (cfg.width - 20.0, cfg.height / 2.0)
    model.ball.velocity = [22.0, 0.0]
    model.ball.kick_cooldown = 0
    model._step_ball()
    assert model.score["Red"] == 1
    assert model.stats["goals"] == 1


def test_ball_follows_owner(factory):
    model = factory()
    owner = model.ball.owner
    assert owner is not None
    for _ in range(10):
        model.step()
    owner = model.ball.owner
    if owner is not None:
        distance = (
            (model.ball.pos[0] - owner.pos[0]) ** 2
            + (model.ball.pos[1] - owner.pos[1]) ** 2
        ) ** 0.5
        assert distance < 30.0


def test_same_seed_is_deterministic():
    def run():
        model = SoccerModel(SimConfig(mode="reactive", seed=11, max_ticks=60, collect_data=False))
        for _ in range(60):
            model.step()
        return model

    first = run()
    second = run()
    for player_a, player_b in zip(first.players, second.players):
        assert player_a.pos == pytest.approx(player_b.pos)
    assert first.ball.pos == pytest.approx(second.ball.pos)


def test_different_modes_run(factory):
    for mode in ("reactive", "bdi", "bdi_plan", "hybrid"):
        model = factory(mode=mode, max_ticks=20)
        while not model.done:
            model.step()
        summary = model.summary()
        assert summary["mode"] == mode
        assert summary["ticks"] == 20
