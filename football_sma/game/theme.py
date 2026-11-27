"""Visual theme and small drawing helpers for the game shell."""

from __future__ import annotations

import math
from pathlib import Path

import pygame

WIDTH = 1280
HEIGHT = 720

BG_TOP = (9, 18, 28)
BG_BOTTOM = (16, 42, 58)
PANEL = (18, 34, 44)
PANEL_ALT = (23, 44, 56)
PANEL_DARK = (12, 24, 32)
BORDER = (45, 82, 102)
BORDER_LIGHT = (82, 132, 154)
TEXT = (232, 242, 238)
TEXT_DIM = (148, 174, 178)
TEXT_MUTED = (104, 132, 140)
ORANGE = (240, 160, 32)
LIME = (184, 233, 134)
RED = (214, 64, 82)
BLUE = (70, 128, 235)
GREEN = (70, 170, 100)
YELLOW = (245, 213, 71)
WHITE = (255, 255, 255)

TEAM_TIER_COLORS = {
    "elite": ORANGE,
    "solid": LIME,
    "mid": (125, 211, 252),
    "outsider": (196, 169, 255),
}

_FONTS: dict[tuple[int, bool], pygame.font.Font] = {}


def font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    cached = _FONTS.get(key)
    if cached is None:
        for name in ("bahnschrift", "segoeui", "arial", "consolas"):
            try:
                cached = pygame.font.SysFont(name, size, bold=bold)
                break
            except Exception:
                continue
        if cached is None:
            cached = pygame.font.Font(None, size)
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
) -> pygame.Rect:
    image = font(size, bold).render(str(value), True, color)
    rect = image.get_rect()
    setattr(rect, anchor, pos)
    surface.blit(image, rect)
    return rect


def panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill: tuple[int, int, int] = PANEL,
    border: tuple[int, int, int] = BORDER,
    radius: int = 10,
    width: int = 1,
) -> None:
    pygame.draw.rect(surface, fill, rect, border_radius=radius)
    if width:
        pygame.draw.rect(surface, border, rect, width, border_radius=radius)


def background(surface: pygame.Surface) -> None:
    height = surface.get_height()
    for index in range(0, height, 6):
        ratio = index / max(1, height)
        color = tuple(
            int(BG_TOP[channel] + (BG_BOTTOM[channel] - BG_TOP[channel]) * ratio)
            for channel in range(3)
        )
        pygame.draw.rect(surface, color, (0, index, surface.get_width(), 6))
    # Subtle stadium arcs.
    overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(overlay, (255, 255, 255, 8), (WIDTH - 120, 80), 260, 2)
    pygame.draw.circle(overlay, (255, 255, 255, 6), (120, HEIGHT - 60), 300, 1)
    for x in range(80, WIDTH, 160):
        pygame.draw.line(overlay, (255, 255, 255, 5), (x, 0), (x - 240, HEIGHT), 1)
    surface.blit(overlay, (0, 0))


def shield(
    surface: pygame.Surface,
    team,
    center: tuple[int, int],
    size: int,
    label: bool = True,
) -> pygame.Rect:
    x, y = center
    half = size // 2
    points = [
        (x - half, y - half),
        (x + half, y - half),
        (x + half, y + half * 0.35),
        (x, y + half),
        (x - half, y + half * 0.35),
    ]
    pygame.draw.polygon(surface, team.secondary_color, points)
    inner = [
        (x - half + 4, y - half + 4),
        (x + half - 4, y - half + 4),
        (x + half - 4, y + half * 0.28),
        (x, y + half - 4),
        (x - half + 4, y + half * 0.28),
    ]
    pygame.draw.polygon(surface, team.primary_color, inner)
    pygame.draw.polygon(surface, team.accent_color, points, 2)
    if label:
        text(surface, team.short_name, (x, y + 1), max(10, size // 4), WHITE, True, "center")
    return pygame.Rect(x - half, y - half, size, size)


def chip(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    color: tuple[int, int, int] = BORDER_LIGHT,
    size: int = 14,
    fill: tuple[int, int, int] = PANEL_DARK,
) -> None:
    panel(surface, rect, fill=fill, border=color, radius=min(10, rect.height // 2))
    text(surface, label, rect.center, size, color, True, "center")


def bar(
    surface: pygame.Surface,
    rect: pygame.Rect,
    value: float,
    color: tuple[int, int, int],
    back: tuple[int, int, int] = (13, 26, 34),
) -> None:
    pygame.draw.rect(surface, back, rect, border_radius=max(2, rect.height // 2))
    width = max(0, min(rect.width, int(rect.width * value / 100.0)))
    if width:
        pygame.draw.rect(
            surface,
            color,
            pygame.Rect(rect.x, rect.y, width, rect.height),
            border_radius=max(2, rect.height // 2),
        )


def ease_out(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1.0 - (1.0 - value) ** 3


def draw_pitch_lines(
    surface: pygame.Surface,
    rect: pygame.Rect,
    line_color: tuple[int, int, int] = (220, 235, 225),
    alpha: int = 120,
) -> None:
    """A light pitch diagram used on menu/lineup screens."""
    overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
    width, height = rect.size
    color = (*line_color, alpha)
    pygame.draw.rect(overlay, color, (1, 1, width - 2, height - 2), 2, border_radius=4)
    pygame.draw.line(overlay, color, (width // 2, 2), (width // 2, height - 2), 2)
    pygame.draw.circle(overlay, color, (width // 2, height // 2), min(width, height) // 7, 2)
    box_w, box_h = int(width * 0.16), int(height * 0.46)
    pygame.draw.rect(
        overlay,
        color,
        (2, (height - box_h) // 2, box_w, box_h),
        2,
    )
    pygame.draw.rect(
        overlay,
        color,
        (width - box_w - 2, (height - box_h) // 2, box_w, box_h),
        2,
    )
    # Mowing stripes.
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
    "GREEN",
    "HEIGHT",
    "LIME",
    "ORANGE",
    "PANEL",
    "PANEL_ALT",
    "PANEL_DARK",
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
    "draw_pitch_lines",
    "ease_out",
    "font",
    "panel",
    "shield",
    "text",
]
