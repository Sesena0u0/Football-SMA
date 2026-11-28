"""Pixel-art visual theme for the game shell.

All menus, buttons and HUD labels share the same palette and pixel fonts so the
game keeps a consistent look from the main menu to the final whistle.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import pygame

WIDTH = 1280
HEIGHT = 720

from ..resources import resource_path

FONT_DIR = resource_path("assets", "fonts")

# --- Pixel palette -----------------------------------------------------------
BG_TOP = (7, 18, 38)
BG_BOTTOM = (18, 66, 58)
PITCH_GREEN = (42, 164, 74)
PITCH_DARK = (28, 126, 56)
PITCH_DEEP = (20, 92, 44)
PANEL = (13, 30, 46)
PANEL_ALT = (20, 46, 62)
PANEL_LIGHT = (29, 62, 78)
PANEL_DARK = (7, 18, 28)
PIXEL_SHADOW = (4, 9, 16)
BORDER = (54, 138, 110)
BORDER_LIGHT = (116, 224, 150)
TEXT = (248, 251, 242)
TEXT_DIM = (172, 208, 192)
TEXT_MUTED = (110, 152, 144)
ORANGE = (255, 166, 32)
GOLD = (255, 214, 64)
LIME = (154, 238, 96)
RED = (238, 74, 76)
BLUE = (82, 162, 255)
GREEN = (74, 208, 116)
YELLOW = (255, 226, 92)
WHITE = (255, 255, 255)
NAVY = (10, 24, 44)

TEAM_TIER_COLORS = {
    "elite": ORANGE,
    "solid": LIME,
    "mid": (125, 211, 252),
    "outsider": (196, 169, 255),
}

_FONTS: dict[tuple[str, int, bool], pygame.font.Font] = {}
_TEXT_CACHE: dict[tuple[str, int, tuple[int, int, int], str], pygame.Surface] = {}
_BACKGROUNDS: dict[tuple[int, int], pygame.Surface] = {}


def _load_font(path: Path, size: int, bold: bool = False) -> pygame.font.Font:
    try:
        return pygame.font.Font(str(path), size)
    except Exception:
        # Fallback if the asset is missing: still readable, just less pixel.
        return pygame.font.SysFont("consolas", size, bold=bold)


def font(size: int, bold: bool = False) -> pygame.font.Font:
    """Readable pixel font for body text."""
    key = ("body", size, bold)
    cached = _FONTS.get(key)
    if cached is None:
        name = "Silkscreen-Bold.ttf" if bold else "Silkscreen-Regular.ttf"
        # Silkscreen is much wider than a system font; scale it down so the
        # existing 1280x720 layouts keep their spacing and do not overlap.
        pixel_size = max(8, int(round(size * 0.78)))
        cached = _load_font(FONT_DIR / name, pixel_size, bold)
        _FONTS[key] = cached
    return cached


def display_font(size: int) -> pygame.font.Font:
    """Chunky arcade pixel font for titles and buttons."""
    key = ("display", size, False)
    cached = _FONTS.get(key)
    if cached is None:
        cached = _load_font(FONT_DIR / "PressStart2P-Regular.ttf", size)
        _FONTS[key] = cached
    return cached


def text(
    surface: pygame.Surface,
    value: str,
    pos: tuple[int, int],
    size: int = 20,
    color: tuple[int, int, int] = TEXT,
    bold: bool = False,
    anchor: str = "topleft",
    shadow: tuple[int, int, int] | None = None,
    shadow_offset: tuple[int, int] = (2, 2),
) -> pygame.Rect:
    key = ("body", str(value), size, color, bold)
    image = _TEXT_CACHE.get(key)
    if image is None:
        image = font(size, bold).render(str(value), True, color)
        _TEXT_CACHE[key] = image
    rect = image.get_rect()
    setattr(rect, anchor, pos)
    if shadow is not None:
        shadow_key = ("body-shadow", str(value), size, shadow, bold)
        shadow_image = _TEXT_CACHE.get(shadow_key)
        if shadow_image is None:
            shadow_image = font(size, bold).render(str(value), True, shadow)
            _TEXT_CACHE[shadow_key] = shadow_image
        surface.blit(shadow_image, rect.move(*shadow_offset))
    surface.blit(image, rect)
    return rect


def display_text(
    surface: pygame.Surface,
    value: str,
    pos: tuple[int, int],
    size: int = 24,
    color: tuple[int, int, int] = TEXT,
    anchor: str = "topleft",
    shadow: tuple[int, int, int] = PIXEL_SHADOW,
    shadow_offset: tuple[int, int] = (4, 4),
) -> pygame.Rect:
    key = ("display", str(value), size, color)
    image = _TEXT_CACHE.get(key)
    if image is None:
        image = display_font(size).render(str(value), True, color)
        _TEXT_CACHE[key] = image
    rect = image.get_rect()
    setattr(rect, anchor, pos)
    if shadow is not None:
        shadow_key = ("display-shadow", str(value), size, shadow)
        shadow_image = _TEXT_CACHE.get(shadow_key)
        if shadow_image is None:
            shadow_image = display_font(size).render(str(value), True, shadow)
            _TEXT_CACHE[shadow_key] = shadow_image
        surface.blit(shadow_image, rect.move(*shadow_offset))
    surface.blit(image, rect)
    return rect


def _lighten(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(min(255, int(channel + (255 - channel) * amount)) for channel in color)


def _darken(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(max(0, int(channel * (1.0 - amount))) for channel in color)


def panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill: tuple[int, int, int] = PANEL,
    border: tuple[int, int, int] = BORDER,
    radius: int = 0,
    width: int = 1,
) -> None:
    """Square pixel panel with a hard drop-shadow and highlighted top edge."""
    # The ``radius`` argument is kept for compatibility with old call sites.
    del radius
    shadow = pygame.Rect(rect.x + 4, rect.y + 4, rect.width, rect.height)
    pygame.draw.rect(surface, PIXEL_SHADOW, shadow)
    pygame.draw.rect(surface, fill, rect)
    pygame.draw.rect(
        surface, _lighten(fill, 0.16), (rect.x + 2, rect.y + 2, rect.width - 4, 2)
    )
    if width:
        border_width = max(2, width + 1)
        pygame.draw.rect(surface, border, rect, border_width)
    # Pixel corner notches.
    for corner in (
        (rect.left, rect.top),
        (rect.right - 3, rect.top),
        (rect.left, rect.bottom - 3),
        (rect.right - 3, rect.bottom - 3),
    ):
        pygame.draw.rect(surface, PIXEL_SHADOW, (*corner, 3, 3))


def chip(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    color: tuple[int, int, int] = BORDER_LIGHT,
    size: int = 14,
    fill: tuple[int, int, int] = PANEL_DARK,
) -> None:
    pygame.draw.rect(surface, fill, rect)
    pygame.draw.rect(surface, color, rect, 2)
    text(surface, label, rect.center, size, color, True, "center")


def bar(
    surface: pygame.Surface,
    rect: pygame.Rect,
    value: float,
    color: tuple[int, int, int],
    back: tuple[int, int, int] = (8, 24, 30),
) -> None:
    pygame.draw.rect(surface, back, rect)
    inner = rect.inflate(-2, -2)
    width = max(0, min(inner.width, int(inner.width * value / 100.0)))
    if width:
        pygame.draw.rect(
            surface,
            color,
            pygame.Rect(inner.x, inner.y, width, inner.height),
        )
        pygame.draw.rect(
            surface,
            _lighten(color, 0.32),
            (inner.x, inner.y, width, max(1, inner.height // 3)),
        )
    pygame.draw.rect(surface, _darken(color, 0.55), rect, 1)


def _build_background(size: tuple[int, int]) -> pygame.Surface:
    """A pixel stadium backdrop shared by every screen outside of matches."""
    width, height = size
    surface = pygame.Surface(size)
    horizon = int(height * 0.54)

    # Sky: chunky gradient bands.
    for y in range(0, horizon, 4):
        ratio = y / max(1, horizon)
        color = tuple(
            int(BG_TOP[channel] + (BG_BOTTOM[channel] - BG_TOP[channel]) * ratio)
            for channel in range(3)
        )
        pygame.draw.rect(surface, color, (0, y, width, 4))

    # Stars / floodlight glows.
    for x, y in ((90, 54), (210, 32), (1090, 40), (1190, 86)):
        pygame.draw.rect(surface, (245, 244, 210), (x, y, 3, 3))
    for x in (150, 1130):
        pygame.draw.rect(surface, (48, 64, 78), (x - 3, 70, 6, 210))
        pygame.draw.rect(surface, (220, 226, 210), (x - 22, 58, 44, 18))
        pygame.draw.rect(surface, (255, 244, 176), (x - 18, 62, 36, 10))
        glow = pygame.Surface((180, 120), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (255, 246, 190, 22), glow.get_rect())
        surface.blit(glow, (x - 90, 40))

    # Upper and lower stands.
    pygame.draw.rect(surface, (12, 28, 44), (0, int(height * 0.15), width, int(height * 0.18)))
    pygame.draw.rect(surface, (18, 40, 52), (0, int(height * 0.17), width, int(height * 0.14)))
    pygame.draw.rect(surface, (10, 26, 36), (0, int(height * 0.31), width, int(height * 0.20)))
    pygame.draw.rect(surface, (16, 46, 48), (0, int(height * 0.34), width, int(height * 0.15)))
    for x in range(20, width, 46):
        pygame.draw.rect(surface, (8, 20, 30), (x, int(height * 0.17), 3, int(height * 0.31)))

    # Crowd pixels (deterministic so the background never flickers).
    rng = random.Random(17)
    crowd_colors = (
        (232, 202, 122),
        (214, 92, 88),
        (112, 172, 228),
        (236, 238, 220),
        (154, 220, 132),
    )
    for row in range(int(height * 0.19), int(height * 0.46), 7):
        for x in range(8, width, 9):
            if rng.random() > 0.42:
                continue
            color = crowd_colors[rng.randrange(len(crowd_colors))]
            pygame.draw.rect(surface, color, (x + rng.randrange(3), row, 2, 2))

    # Advertising ribbon between stands and pitch.
    pygame.draw.rect(surface, (8, 18, 28), (0, int(height * 0.50), width, 14))
    for x in range(0, width, 160):
        pygame.draw.rect(surface, (26, 70, 62), (x + 4, int(height * 0.50) + 3, 152, 8))
        pygame.draw.rect(surface, (54, 138, 110), (x + 10, int(height * 0.50) + 5, 42, 4))

    # Pitch at the bottom with pixel mowing stripes and markings.
    pygame.draw.rect(surface, PITCH_DARK, (0, horizon, width, height - horizon))
    stripe = width // 14
    for index in range(14):
        if index % 2 == 0:
            pygame.draw.rect(surface, PITCH_GREEN, (index * stripe, horizon, stripe, height - horizon))
    pygame.draw.rect(surface, (212, 236, 208), (0, horizon, width, 3))
    pygame.draw.rect(surface, (212, 236, 208), (0, height - 4, width, 4))
    pygame.draw.rect(surface, (212, 236, 208), (width // 2 - 2, horizon, 4, height - horizon))
    pygame.draw.circle(
        surface, (212, 236, 208), (width // 2, horizon + (height - horizon) // 2), 64, 3
    )
    pygame.draw.circle(
        surface, (212, 236, 208), (width // 2, horizon + (height - horizon) // 2), 5
    )
    # Technical areas.
    pygame.draw.rect(surface, (196, 222, 190), (0, horizon, 130, height - horizon), 2)
    pygame.draw.rect(
        surface, (196, 222, 190), (width - 130, horizon, 130, height - horizon), 2
    )

    # Scanlines + vignette for the retro CRT feel.
    overlay = pygame.Surface(size, pygame.SRCALPHA)
    for y in range(0, height, 4):
        pygame.draw.line(overlay, (0, 0, 0, 20), (0, y), (width, y))
    pygame.draw.rect(overlay, (4, 10, 16, 54), (0, 0, width, 42))
    pygame.draw.rect(overlay, (4, 10, 16, 54), (0, height - 42, width, 42))
    surface.blit(overlay, (0, 0))
    return surface


def background(surface: pygame.Surface) -> None:
    key = surface.get_size()
    backdrop = _BACKGROUNDS.get(key)
    if backdrop is None:
        backdrop = _build_background(key)
        _BACKGROUNDS[key] = backdrop
    surface.blit(backdrop, (0, 0))


def shield(
    surface: pygame.Surface,
    team,
    center: tuple[int, int],
    size: int,
    label: bool = True,
) -> pygame.Rect:
    x, y = center
    half = size // 2
    # Pixel-style shield: stepped corners instead of a smooth curve.
    points = [
        (x - half, y - half),
        (x + half, y - half),
        (x + half, y + half * 0.30),
        (x + half * 0.55, y + half * 0.75),
        (x, y + half),
        (x - half * 0.55, y + half * 0.75),
        (x - half, y + half * 0.30),
    ]
    pygame.draw.polygon(surface, team.secondary_color, points)
    inner = [
        (x - half + 5, y - half + 5),
        (x + half - 5, y - half + 5),
        (x + half - 5, y + half * 0.24),
        (x + half * 0.48, y + half * 0.65),
        (x, y + half - 5),
        (x - half * 0.48, y + half * 0.65),
        (x - half + 5, y + half * 0.24),
    ]
    pygame.draw.polygon(surface, team.primary_color, inner)
    pygame.draw.polygon(surface, team.accent_color, points, 3)
    if label:
        text(
            surface,
            team.short_name,
            (x, y + 1),
            max(9, size // 4),
            WHITE,
            True,
            "center",
            shadow=PIXEL_SHADOW,
        )
    return pygame.Rect(x - half, y - half, size, size)


def ease_out(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1.0 - (1.0 - value) ** 3


def draw_pitch_lines(
    surface: pygame.Surface,
    rect: pygame.Rect,
    line_color: tuple[int, int, int] = (220, 235, 225),
    alpha: int = 120,
) -> None:
    """A pixel pitch diagram used on menu/lineup screens."""
    overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
    width, height = rect.size
    color = (*line_color, alpha)
    pygame.draw.rect(overlay, color, (1, 1, width - 2, height - 2), 2)
    pygame.draw.line(overlay, color, (width // 2, 2), (width // 2, height - 2), 2)
    pygame.draw.circle(overlay, color, (width // 2, height // 2), min(width, height) // 7, 2)
    box_w, box_h = int(width * 0.16), int(height * 0.46)
    pygame.draw.rect(overlay, color, (2, (height - box_h) // 2, box_w, box_h), 2)
    pygame.draw.rect(
        overlay,
        color,
        (width - box_w - 2, (height - box_h) // 2, box_w, box_h),
        2,
    )
    for index in range(0, width, max(30, width // 12)):
        pygame.draw.rect(
            overlay,
            (255, 255, 255, 5),
            (index, 2, max(14, width // 24), height - 4),
        )
    surface.blit(overlay, rect.topleft)


__all__ = [
    "BG_BOTTOM",
    "BG_TOP",
    "BLUE",
    "BORDER",
    "BORDER_LIGHT",
    "GOLD",
    "GREEN",
    "HEIGHT",
    "LIME",
    "NAVY",
    "ORANGE",
    "PANEL",
    "PANEL_ALT",
    "PANEL_DARK",
    "PANEL_LIGHT",
    "PITCH_DARK",
    "PITCH_DEEP",
    "PITCH_GREEN",
    "PIXEL_SHADOW",
    "RED",
    "TEAM_TIER_COLORS",
    "TEXT",
    "TEXT_DIM",
    "TEXT_MUTED",
    "WHITE",
    "WIDTH",
    "YELLOW",
    "background",
    "bar",
    "chip",
    "display_font",
    "display_text",
    "draw_pitch_lines",
    "ease_out",
    "font",
    "panel",
    "shield",
    "text",
]
