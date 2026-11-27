from football_sma.experiments import run_episode
from football_sma.metrics import aggregate


def test_episode_smoke_all_modes():
    for mode in ("reactive", "bdi", "bdi_plan", "hybrid"):
        _model, row = run_episode(mode=mode, seed=3, max_ticks=25)
        assert row["mode"] == mode
        assert row["ticks"] == 25
        assert row["passes"] >= row["passes_completed"]
        assert 0.0 <= row["pass_success"] <= 1.0


def test_aggregate_metrics():
    rows = [
        {"mode": "reactive", "goals": 1, "passes": 4, "pass_success": 0.5},
        {"mode": "reactive", "goals": 3, "passes": 6, "pass_success": 0.6},
        {"mode": "bdi", "goals": 2, "passes": 5, "pass_success": 0.4},
    ]
    result = aggregate(rows)
    by_mode = {row["mode"]: row for row in result}
    assert by_mode["reactive"]["episodes"] == 2
    assert by_mode["reactive"]["goals_mean"] == 2.0
    assert by_mode["bdi"]["goals_mean"] == 2.0
