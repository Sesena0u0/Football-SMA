"""Smoke tests for the game renderer: dugouts, coaches and pitch furniture."""

from __future__ import annotations

import math
import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from football_sma.game import theme
from football_sma.game.app import GameState, SquadScreen
from football_sma.game.lineup import new_lineup
from football_sma.game.render import MatchRenderer
from football_sma.game.session import STATE_CELEBRATION, MatchSession, MatchSettings
from football_sma.game.teams import load_teams
from football_sma.sprites import SpriteBank


@pytest.fixture(autouse=True)
def _display():
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    yield
    pygame.display.quit()


@pytest.fixture
def session():
    teams = load_teams()
    home, away = teams[0], teams[1]
    settings = MatchSettings(
        home,
        away,
        new_lineup(home, 5, "2-2"),
        new_lineup(away, 5, "2-2"),
        players_per_team=5,
        half_minutes=1,
        seed=3,
    )
    session = MatchSession(settings)
    session.start_kickoff()
    return session


def test_lineup_role_change_keeps_single_goalkeeper():
    teams = load_teams()
    state = GameState(teams)
    state.home, state.away = teams[0], teams[1]
    state.players_per_team = 5
    state.ensure_lineups()
    app = SimpleNamespace(state=state, mouse=(0, 0), pop=lambda: None, push=lambda s: None)
    screen = SquadScreen(app)
    lineup = screen.lineup

    selected = lineup.starter_ids[-1]
    screen.selected = selected
    screen.change_role("DEF")
    index = lineup.starter_ids.index(selected)
    assert lineup.slots[index].role == "DEF"

    # Exactly one goalkeeper remains in the XI.
    keepers = [
        slot.role for slot in lineup.slots
    ].count("GK")
    assert keepers == 1

    # A field player cannot be turned into a second goalkeeper.
    outfield = next(
        player_id
        for player_id in lineup.starter_ids
        if "GK" not in lineup.team.player(player_id).positions
    )
    screen.selected = outfield
    screen.change_role("GK")
    assert screen.error


def test_dugout_pixel_art_asset_is_loaded():
    bank = SpriteBank()
    assert bank.dugout_image is not None
    assert bank.dugout_image.get_size() == (96, 40)
    scaled = bank.dugout(120, 50)
    assert scaled is not None
    assert scaled.get_size() == (120, 50)


def test_match_renderer_draws_dugouts_and_coaches(session):
    renderer = MatchRenderer(session)
    renderer.mode = "full"
    renderer._camera_ready = False
    surface = pygame.Surface((theme.WIDTH, theme.HEIGHT))
    renderer.draw(surface)
    # Un entraîneur par équipe est préparé pendant le rendu.
    assert {key[0] for key in renderer._coach_cache} == {"Red", "Blue"}
    # Les panneaux LED ont rendu leurs textes animés.
    assert renderer._ad_text_cache


def test_coach_celebrates_when_his_team_scores(session):
    renderer = MatchRenderer(session)
    session.model.goal_events.append(
        {"tick": session.model.match_tick, "team": "Red"}
    )
    assert renderer._coach_celebrating("Red")
    assert not renderer._coach_celebrating("Blue")


def test_camera_cuts_to_the_scoring_bench(session):
    renderer = MatchRenderer(session)
    session.state = STATE_CELEBRATION
    session.celebration = SimpleNamespace(
        team_key="Red", elapsed=2.0, total=4.0
    )
    target = renderer._celebration_bench_target()
    assert target is not None
    assert target[1] > session.model.cfg.height
    session.celebration.team_key = "Blue"
    target = renderer._celebration_bench_target()
    assert target is not None
    assert target[0] > session.model.cfg.width / 2.0


def test_track_curve_stays_outside_pitch_and_ads(session):
    renderer = MatchRenderer(session)
    cfg = session.model.cfg
    radius = cfg.height / 2.0 + renderer.apron_y
    left_cap = -renderer.track_inner_x + radius
    right_cap = cfg.width + renderer.track_inner_x - radius
    cy = cfg.height / 2.0
    thickness = max(5.0, renderer.apron_y * 0.18)
    gap = renderer.apron_y * 0.02
    ad_x = cfg.goal_depth + gap + thickness

    points = [
        (0.0, 0.0),
        (cfg.width, 0.0),
        (0.0, cfg.height),
        (cfg.width, cfg.height),
        (-ad_x, 0.0),
        (-ad_x, cfg.height),
        (cfg.width + ad_x, 0.0),
        (cfg.width + ad_x, cfg.height),
    ]
    for x, y in points:
        cap_x = left_cap if x <= cfg.width / 2.0 else right_cap
        distance = math.hypot(x - cap_x, y - cy)
        assert distance <= radius - 10.0


def test_dugouts_stay_inside_the_full_camera(session):
    renderer = MatchRenderer(session)
    cfg = session.model.cfg
    # La marge basse doit laisser la place au banc et à l'entraîneur.
    assert renderer.goal_margin >= cfg.height * 0.10
    renderer.mode = "full"
    renderer._camera_ready = False
    renderer._update_camera()
    bench_top = cfg.height + renderer.apron_y * 0.34
    screen_top = renderer._p((0.0, bench_top))[1]
    assert screen_top < theme.HEIGHT
