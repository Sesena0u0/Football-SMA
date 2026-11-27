"""Tests de l'habillage pixel art (sprites joueurs, gardien, ballon)."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from football_sma.sprites import SpriteBank, direction_from_velocity
from football_sma.viewer import Viewer


@pytest.fixture(autouse=True)
def _display():
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    yield
    pygame.display.quit()


def _opaque_colours(surface: pygame.Surface) -> set[tuple[int, int, int]]:
    colours: set[tuple[int, int, int]] = set()
    for x in range(surface.get_width()):
        for y in range(surface.get_height()):
            color = surface.get_at((x, y))
            if color.a > 0:
                colours.add((color.r, color.g, color.b))
    return colours


def test_direction_from_velocity():
    assert direction_from_velocity(2.0, 0.2) == "right"
    assert direction_from_velocity(-0.1, -2.0) == "up"
    assert direction_from_velocity(-2.0, 1.0) == "left"
    assert direction_from_velocity(0.0, 3.0) == "down"
    assert direction_from_velocity(0.0, 0.0, "left") == "left"


def test_sprite_bank_loads_frames():
    bank = SpriteBank()
    assert bank.available, bank.error
    image = bank.player_frame("player", "Blue", "run", "right", 0, 32)
    assert image is not None
    assert image.get_size() == (32, 32)
    assert image.get_at((0, 0)).a == 0
    assert any(
        image.get_at((x, y)).a > 0
        for x in range(32)
        for y in range(32)
    )


def test_red_kit_is_recoloured_without_blue():
    bank = SpriteBank()
    red = bank.player_frame("player", "Red", "idle", "down", 0, 64)
    blue = bank.player_frame("player", "Blue", "idle", "down", 0, 64)
    assert red is not None and blue is not None
    red_colours = _opaque_colours(red)
    blue_colours = _opaque_colours(blue)
    assert (196, 40, 58) in red_colours
    assert (47, 98, 196) not in red_colours
    assert (47, 98, 196) in blue_colours


def test_keeper_variants_and_dive_rotation():
    bank = SpriteBank()
    red_keeper = bank.player_frame("keeper", "Red", "idle", "down", 0, 48)
    blue_keeper = bank.player_frame("keeper", "Blue", "idle", "down", 0, 48)
    assert red_keeper is not None and blue_keeper is not None
    assert (224, 184, 28) in _opaque_colours(red_keeper)
    assert (47, 98, 196) in _opaque_colours(blue_keeper)
    dive = bank.player_frame("keeper", "Red", "dive", "down", 0, 48, -90)
    assert dive is not None
    assert dive.get_size() == (48, 48)


def test_frames_are_cached_and_ball_loads():
    bank = SpriteBank()
    first = bank.player_frame("player", "Blue", "run", "up", 1, 40)
    second = bank.player_frame("player", "Blue", "run", "up", 1, 40)
    assert first is second
    ball = bank.ball_frame(0, 16)
    assert ball is not None
    assert ball.get_size() == (16, 16)
    assert ball.get_at((0, 0)).a == 0


def test_missing_assets_fall_back():
    bank = SpriteBank(Path("assets/does-not-exist"))
    assert not bank.available
    assert bank.player_frame("player", "Blue", "run", "right", 0, 32) is None
    assert bank.ball_frame(0, 16) is None


def test_viewer_draws_with_sprites(factory):
    model = factory("reactive", max_ticks=30)
    viewer = Viewer(model)
    assert viewer.sprites.available
    for _ in range(12):
        model.step()
    viewer.draw()
    viewer.view_mode = "full"
    viewer._camera_ready = False
    viewer.draw()


def test_viewer_draws_dynamic_goal_net(factory):
    model = factory("reactive", max_ticks=30)
    viewer = Viewer(model)
    cfg = model.cfg
    model.ball.owner = None
    model.ball.pos = (cfg.width - 20.0, cfg.height / 2.0)
    model.ball.velocity = [22.0, 0.0]
    model.ball.kick_cooldown = 0
    model._step_ball()
    assert model.goal_pause > 0
    for _ in range(6):
        model._step_goal_pause()
    assert model.net_impulse > 0.0
    viewer.draw()
    viewer.view_mode = "full"
    viewer._camera_ready = False
    viewer.draw()


def test_ball_is_sorted_behind_or_in_front(factory, monkeypatch):
    model = factory("reactive", max_ticks=30)
    viewer = Viewer(model)
    player = model.players[0]
    calls: list[tuple[str, int | None]] = []
    monkeypatch.setattr(
        viewer, "_draw_player", lambda p: calls.append(("player", p.unique_id))
    )
    monkeypatch.setattr(viewer, "_draw_ball", lambda: calls.append(("ball", None)))

    model.ball.pos = [player.pos[0], player.pos[1] - 20.0]
    viewer.draw()
    assert calls.index(("ball", None)) < calls.index(
        ("player", player.unique_id)
    )

    calls.clear()
    model.ball.pos = [player.pos[0], player.pos[1]]
    viewer.draw()
    assert calls.index(("ball", None)) > calls.index(
        ("player", player.unique_id)
    )

    calls.clear()
    model.ball.pos = [player.pos[0], player.pos[1] + 30.0]
    viewer.draw()
    assert calls.index(("ball", None)) > calls.index(
        ("player", player.unique_id)
    )
