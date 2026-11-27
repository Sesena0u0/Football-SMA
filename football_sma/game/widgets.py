"""Small immediate-mode widgets used by the game screens."""

from __future__ import annotations

from typing import Callable

import pygame

from . import theme
from .audio import AUDIO


def _display_label(label: str, size: int, width: int) -> tuple[pygame.Surface, int]:
    """Render a chunky pixel label, shrinking it until it fits the button."""
    size = max(8, size)
    while size > 8:
        image = theme.display_font(size).render(label, True, theme.WHITE)
        if image.get_width() <= max(20, width - 22):
            return image, size
        size -= 1
    image = theme.display_font(size).render(label, True, theme.WHITE)
    return image, size


class Button:
    def __init__(
        self,
        rect: pygame.Rect,
        label: str,
        on_click: Callable[[], None] | None = None,
        *,
        primary: bool = False,
        danger: bool = False,
        enabled: bool = True,
        size: int = 16,
        hint: str = "",
        selected: bool = False,
    ) -> None:
        self.rect = rect
        self.label = label
        self.on_click = on_click
        self.primary = primary
        self.danger = danger
        self.enabled = enabled
        self.size = size
        self.hint = hint
        self.pressed = False
        self.selected = selected
        self._hovered = False
        self._label_cache: tuple[tuple[str, int], pygame.Surface, int] | None = None

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.enabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was_pressed = self.pressed
            self.pressed = False
            if was_pressed and self.rect.collidepoint(event.pos):
                AUDIO.click()
                if self.on_click is not None:
                    self.on_click()
                return True
        return False

    def _palette(
        self, hover: bool
    ) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
        if not self.enabled:
            return theme.PANEL_ALT, theme.TEXT_MUTED, theme.TEXT_MUTED
        if self.primary:
            fill = theme.GOLD if hover else theme.ORANGE
            return fill, theme.WHITE, theme.PANEL_DARK
        if self.danger:
            fill = theme.RED if hover else (172, 44, 52)
            return fill, (255, 206, 196), theme.PANEL_DARK
        if self.selected:
            fill = theme.GREEN if hover else (36, 142, 78)
            return fill, theme.LIME, theme.PANEL_DARK
        fill = theme.PANEL_LIGHT if hover else theme.PANEL_ALT
        return fill, (theme.BORDER_LIGHT if hover else theme.BORDER), theme.TEXT

    def draw(self, surface: pygame.Surface, mouse: tuple[int, int]) -> None:
        hover = self.enabled and self.rect.collidepoint(mouse)
        if hover and not self._hovered:
            AUDIO.hover()
        self._hovered = hover

        fill, border, text_color = self._palette(hover)
        rect = self.rect.move(0, 3) if self.pressed else self.rect
        shadow = rect.move(4, 4) if not self.pressed else rect.move(1, 2)
        pygame.draw.rect(surface, theme.PIXEL_SHADOW, shadow)

        pygame.draw.rect(surface, fill, rect)
        # Bevel: bright top-left, dark bottom-right.
        pygame.draw.rect(surface, theme._lighten(fill, 0.30), (rect.x, rect.y, rect.w, 3))
        pygame.draw.rect(surface, theme._lighten(fill, 0.16), (rect.x, rect.y, 3, rect.h))
        pygame.draw.rect(
            surface, theme._darken(fill, 0.35), (rect.x, rect.bottom - 3, rect.w, 3)
        )
        pygame.draw.rect(
            surface, theme._darken(fill, 0.30), (rect.right - 3, rect.y, 3, rect.h)
        )
        pygame.draw.rect(surface, border, rect, 3)
        # Inner pixel frame.
        pygame.draw.rect(surface, theme.PIXEL_SHADOW, rect.inflate(-8, -8), 1)

        if self._label_cache is None or self._label_cache[0] != (self.label, self.size):
            image, fitted = _display_label(self.label, self.size, rect.width)
            self._label_cache = ((self.label, self.size), image, fitted)
        image = self._label_cache[1]
        label_rect = image.get_rect(center=rect.center)
        if self.pressed:
            label_rect = label_rect.move(1, 2)
        shadow_image = theme.display_font(self._label_cache[2]).render(
            self.label, True, theme.PIXEL_SHADOW
        )
        surface.blit(shadow_image, label_rect.move(2, 2))
        tinted = image.copy()
        tinted.fill((*text_color, 255), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(tinted, label_rect)


def mouse_click(event: pygame.event.Event) -> bool:
    return event.type == pygame.MOUSEBUTTONUP and event.button == 1


__all__ = ["Button", "mouse_click"]
