import pytest

from football_sma.config import SimConfig
from football_sma.model import SoccerModel


@pytest.fixture
def factory():
    def make(mode: str = "reactive", seed: int = 1, max_ticks: int = 200, **kwargs):
        cfg = SimConfig(
            mode=mode,
            seed=seed,
            max_ticks=max_ticks,
            collect_data=False,
            **kwargs,
        )
        return SoccerModel(cfg)

    return make


def player(model: SoccerModel, team: str, role: str, slot: int | None = None):
    candidates = [p for p in model.team_players[team] if p.role == role]
    if slot is None:
        return candidates[0]
    return candidates[slot]
