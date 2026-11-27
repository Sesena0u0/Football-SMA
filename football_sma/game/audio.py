"""Small audio manager for menu and match sound effects.

The MCP Pixabay integration only exposes images/videos, not audio, so these
WAV files are generated locally (numpy) and are free to use with the project.
"""

from __future__ import annotations

from pathlib import Path

import pygame

SOUND_DIR = Path(__file__).resolve().parents[2] / "assets" / "sounds"

SOUND_FILES = {
    "hover": "ui_hover.wav",
    "click": "ui_click.wav",
    "kick": "kick.wav",
    "pass": "pass.wav",
    "tackle": "tackle.wav",
    "whistle": "whistle_short.wav",
    "whistle_long": "whistle_long.wav",
    "whistle_goal": "whistle_goal.wav",
    "goal": "goal.wav",
    "celebration": "celebration.wav",
    "crowd": "crowd_loop.wav",
    "halftime": "halftime.wav",
    "fulltime": "fulltime.wav",
}


class SoundManager:
    def __init__(self) -> None:
        self.available = False
        self.active = True
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.crowd_channel: pygame.mixer.Channel | None = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            self.available = True
        except Exception:
            return
        for name, filename in SOUND_FILES.items():
            path = SOUND_DIR / filename
            if not path.exists():
                continue
            try:
                self.sounds[name] = pygame.mixer.Sound(str(path))
            except Exception:
                continue
        if not self.sounds:
            self.available = False

    def set_active(self, active: bool) -> None:
        self.active = bool(active)
        if not self.active:
            self.stop_crowd()

    def play(self, name: str, volume: float = 0.7) -> None:
        if not (self.available and self.active):
            return
        sound = self.sounds.get(name)
        if sound is None:
            return
        channel = sound.play()
        if channel is not None:
            channel.set_volume(max(0.0, min(1.0, volume)))

    def hover(self) -> None:
        self.play("hover", 0.25)

    def click(self) -> None:
        self.play("click", 0.45)

    def goal(self) -> None:
        self.play("goal", 0.9)

    def whistle(self) -> None:
        self.play("whistle", 0.55)

    def whistle_long(self) -> None:
        self.play("whistle_long", 0.55)

    def start_crowd(self) -> None:
        if not (self.available and self.active):
            return
        sound = self.sounds.get("crowd")
        if sound is None:
            return
        if self.crowd_channel is not None and self.crowd_channel.get_busy():
            return
        self.crowd_channel = sound.play(loops=-1, fade_ms=600)
        if self.crowd_channel is not None:
            self.crowd_channel.set_volume(0.16)

    def stop_crowd(self) -> None:
        if self.crowd_channel is not None:
            self.crowd_channel.fadeout(500)
            self.crowd_channel = None


AUDIO = SoundManager()

__all__ = ["AUDIO", "SOUND_DIR", "SoundManager"]
