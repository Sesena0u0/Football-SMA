"""Small layout helpers: anchors, centring, rows, stacks and grids."""

from __future__ import annotations

import pygame


def center(rect: pygame.Rect) -> tuple[int, int]:
    return rect.center


def center_x(rect: pygame.Rect) -> int:
    return rect.centerx


def center_y(rect: pygame.Rect) -> int:
    return rect.centery


def anchor(
    rect: pygame.Rect,
    width: int,
    height: int,
    horizontal: str = "center",
    vertical: str = "center",
    margin: int = 0,
) -> pygame.Rect:
    """Place a child rect inside a parent with named anchors."""
    if horizontal == "left":
        x = rect.left + margin
    elif horizontal == "right":
        x = rect.right - width - margin
    else:
        x = rect.centerx - width // 2
    if vertical == "top":
        y = rect.top + margin
    elif vertical == "bottom":
        y = rect.bottom - height - margin
    else:
        y = rect.centery - height // 2
    return pygame.Rect(x, y, width, height)


def grid(
    rect: pygame.Rect,
    columns: int,
    rows: int,
    gap_x: int = 0,
    gap_y: int = 0,
) -> list[pygame.Rect]:
    cell_w = (rect.width - gap_x * (columns - 1)) // max(1, columns)
    cell_h = (rect.height - gap_y * (rows - 1)) // max(1, rows)
    cells = []
    for row in range(rows):
        for column in range(columns):
            cells.append(
                pygame.Rect(
                    rect.x + column * (cell_w + gap_x),
                    rect.y + row * (cell_h + gap_y),
                    cell_w,
                    cell_h,
                )
            )
    return cells


def row(rect: pygame.Rect, count: int, gap: int = 0) -> list[pygame.Rect]:
    cell_w = (rect.width - gap * (count - 1)) // max(1, count)
    return [
        pygame.Rect(rect.x + index * (cell_w + gap), rect.y, cell_w, rect.height)
        for index in range(count)
    ]


def stack(rect: pygame.Rect, heights: list[int], gap: int = 0) -> list[pygame.Rect]:
    result = []
    y = rect.y
    for height in heights:
        result.append(pygame.Rect(rect.x, y, rect.width, height))
        y += height + gap
    return result


def fit_text(text: str, size: int, max_width: int) -> str:
    """Approximate ellipsis without creating a font (used in card layouts)."""
    # Rough width: a pixel-font glyph is around 0.58 * size.
    max_chars = max(3, int(max_width / max(1, size * 0.58)))
    if len(text) <= max_chars:
        return text
    return text[: max(0, max_chars - 3)].rstrip() + "..."


__all__ = ["anchor", "center", "center_x", "center_y", "fit_text", "grid", "row", "stack"]
