"""Match clock: a football timer, not a raw simulation tick counter."""

from __future__ import annotations

from dataclasses import dataclass

TICK_RATE = 60
HALF_GAME_SECONDS = 45 * 60


@dataclass
class MatchClock:
    half_minutes: int = 4
    added_first: int = 90
    added_second: int = 120
    half: int = 1
    half_ticks: int = 0

    @property
    def seconds_per_tick(self) -> float:
        return HALF_GAME_SECONDS / max(1, self.half_minutes * 60 * TICK_RATE)

    @property
    def current_added(self) -> int:
        return self.added_first if self.half == 1 else self.added_second

    @property
    def end_ticks(self) -> int:
        return int((HALF_GAME_SECONDS + self.current_added) / self.seconds_per_tick)

    @property
    def game_seconds(self) -> float:
        return (self.half - 1) * HALF_GAME_SECONDS + self.half_ticks * self.seconds_per_tick

    @property
    def elapsed_added(self) -> int:
        raw = int(self.game_seconds - self.half * HALF_GAME_SECONDS)
        return max(0, raw)

    def tick(self) -> bool:
        """Advance one simulation tick. Returns True at the end of the half."""
        self.half_ticks += 1
        return self.half_ticks >= self.end_ticks

    def start_second_half(self) -> None:
        self.half = 2
        self.half_ticks = 0

    def finish(self) -> None:
        self.half_ticks = self.end_ticks

    def clock_text(self) -> str:
        seconds = int(self.game_seconds)
        if self.half == 1:
            seconds = min(seconds, HALF_GAME_SECONDS + self.added_first)
        else:
            seconds = min(seconds, 2 * HALF_GAME_SECONDS + self.added_second)
        minutes = seconds // 60
        return f"{minutes:02d}:{seconds % 60:02d}"

    def added_text(self) -> str:
        added = self.elapsed_added
        if added <= 0:
            return ""
        return f"+{added // 60}:{added % 60:02d}"

    def period_text(self) -> str:
        if self.half == 1:
            return "1ST HALF"
        return "2ND HALF"

    def game_minute_for_tick(self, tick: int) -> int:
        seconds = tick * self.seconds_per_tick
        return max(0, min(120, int(seconds // 60)))


__all__ = ["HALF_GAME_SECONDS", "MatchClock", "TICK_RATE"]
