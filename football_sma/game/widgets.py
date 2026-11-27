"""Small immediate-mode widgets used by the game screens."""

from __future__ import annotations

from typing import Callable

import pygame

from . import theme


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
        size: int = 20,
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
                if self.on_click is not None:
                    self.on_click()
                return True
        return False

    def draw(self, surface: pygame.Surface, mouse: tuple[int, int]) -> None:
        hover = self.enabled and self.rect.collidepoint(mouse)
        if self.primary:
            fill = theme.ORANGE if hover else (196, 126, 22)
            border = theme.ORANGE
            color = (24, 20, 12)
        elif self.danger:
            fill = (104, 34, 46) if hover else (66, 25, 34)
            border = theme.RED
            color = theme.TEXT
        elif self.selected:
            fill = (40, 84, 88)
            border = theme.LIME
            color = theme.TEXT
        else:
            fill = (31, 56, 68) if hover else theme.PANEL_ALT
            border = theme.BORDER_LIGHT if hover else theme.BORDER
            color = theme.TEXT if self.enabled else theme.TEXT_MUTED
        panel = self.rect.move(0, 2) if self.pressed else self.rect
        theme.panel(surface, panel, fill=fill, border=border, radius=8)
        theme.text(
            surface,
            self.label,
            panel.center,
            self.size,
            color,
            True,
            "center",
        )


def mouse_click(event: pygame.event.Event) -> bool:
    return event.type == pygame.MOUSEBUTTONUP and event.button == 1


__all__ = ["Button", "mouse_click"]
