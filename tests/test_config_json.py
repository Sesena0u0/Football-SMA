import json
from pathlib import Path

import pytest

from football_sma.config import SimConfig
from football_sma.model import SoccerModel


def test_load_slow_config():
    cfg = SimConfig.from_json("config/lent_5v5.json")
    assert cfg.rosters is not None
    assert len(cfg.rosters["Red"]) == 5
    model = SoccerModel(cfg)
    assert len(model.players) == 10
    red_fwd = next(p for p in model.team_players["Red"] if p.role == "FWD")
    assert red_fwd.speed == pytest.approx(2.5)
    assert cfg.shot_speed == 15
    assert cfg.pass_speed_max == 12


def test_load_3v3_config():
    cfg = SimConfig.from_json("config/3v3.json")
    model = SoccerModel(cfg)
    assert len(model.players) == 6
    assert len(model.team_players["Red"]) == 3
    assert len(model.team_players["Blue"]) == 3


def test_load_11v11_large_field():
    cfg = SimConfig.from_json("config/11v11_grand.json")
    model = SoccerModel(cfg)
    assert cfg.width == 1600
    assert cfg.height == 900
    assert len(model.players) == 22
    assert len(model.team_players["Red"]) == 11
    assert len(model.team_players["Blue"]) == 11
    assert sum(1 for p in model.team_players["Red"] if p.role == "GK") == 1
    assert sum(1 for p in model.team_players["Red"] if p.role == "FWD") == 2


def test_absolute_coordinates_and_positions(tmp_path: Path):
    data = {
        "field": {"width": 800, "height": 500},
        "coordinates": "absolute",
        "ball": {"shot_speed": 13, "pass_speed_min": 5, "pass_speed_max": 9},
        "simulation": {"max_ticks": 20, "mode": "reactive"},
        "teams": {
            "Red": [{"role": "GK", "position": [100, 200], "speed": 2.0}],
            "Blue": [{"role": "GK", "position": [700, 300], "speed": 2.0}],
        },
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    cfg = SimConfig.from_json(path)
    model = SoccerModel(cfg)
    red = model.team_players["Red"][0]
    blue = model.team_players["Blue"][0]
    assert red.home_pos == pytest.approx((100.0, 200.0))
    assert blue.home_pos == pytest.approx((700.0, 300.0))
    assert red.speed == 2.0
    assert cfg.shot_speed == 13


def test_field_coordinates_are_mirrored(tmp_path: Path):
    data = {
        "field": {"width": 800, "height": 500},
        "coordinates": "field",
        "teams": {
            "Red": [{"role": "FWD", "position": [0.75, 0.25], "speed": 2.5}],
            "Blue": [{"role": "FWD", "position": [0.75, 0.25], "speed": 2.5}],
        },
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    model = SoccerModel(SimConfig.from_json(path))
    red = model.team_players["Red"][0]
    blue = model.team_players["Blue"][0]
    assert red.home_pos == pytest.approx((600.0, 125.0))
    assert blue.home_pos == pytest.approx((600.0, 125.0))


def test_invalid_config_is_rejected(tmp_path: Path):
    data = {
        "teams": {
            "Red": [{"role": "ATTAQUANT", "position": [0.5, 0.5], "speed": 2.0}],
            "Blue": [{"role": "GK", "position": [0.5, 0.5], "speed": 2.0}],
        }
    }
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        SimConfig.from_json(path)


def test_player_attributes_and_derived_speed(tmp_path: Path):
    data = {
        "coordinates": "own_goal",
        "teams": {
            "Red": [
                {
                    "role": "MID",
                    "position": [0.4, 0.5],
                    "attributes": {
                        "pace": 90,
                        "short_passing": 88,
                        "strength": 75,
                        "finishing": 70,
                    },
                }
            ],
            "Blue": [{"role": "GK", "position": [0.05, 0.5], "speed": 1.8}],
        },
    }
    path = tmp_path / "attributes.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    cfg = SimConfig.from_json(path)
    spec = cfg.rosters["Red"][0]
    assert spec.attributes.pace == 90
    assert spec.attributes.short_passing == 88
    assert spec.speed == pytest.approx(0.9 + 90 * 0.024)
    model = SoccerModel(cfg)
    red_mid = model.team_players["Red"][0]
    assert red_mid.attributes.strength == 75
