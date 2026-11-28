"""Game shell: main menu, team selection, match setup, line-up and match."""

from __future__ import annotations

import copy
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

import pygame

from . import theme
from .session import (
    STATE_CELEBRATION,
    STATE_FULLTIME,
    STATE_HALFTIME,
    STATE_PAUSED,
    STATE_PLAYING,
    STATE_PRE_KICKOFF,
    MatchSession,
    MatchSettings,
)
from .formations import formations_for
from .lineup import Lineup, compatibility, new_lineup
from .render import MatchRenderer
from .audio import AUDIO
from ..resources import resource_path, user_data_path
from .teams import PlayerData, TeamData, load_teams
from .widgets import Button

SAVE_DIR = user_data_path("saves")


@dataclass
class GameState:
    teams: list[TeamData]
    home: TeamData | None = None
    away: TeamData | None = None
    players_per_team: int = 11
    half_minutes: int = 4
    difficulty: str = "Professional"
    sim_speed: float = 1.0
    camera: str = "follow"
    show_labels: bool = True
    sound_enabled: bool = True
    home_lineup: Lineup | None = None
    away_lineup: Lineup | None = None

    def reset_selection(self) -> None:
        self.home = None
        self.away = None
        self.home_lineup = None
        self.away_lineup = None

    def ensure_lineups(self) -> None:
        if self.home is None or self.away is None:
            return
        if (
            self.home_lineup is None
            or self.home_lineup.team.team_id != self.home.team_id
            or self.home_lineup.players_per_team != self.players_per_team
        ):
            self.home_lineup = new_lineup(
                self.home, self.players_per_team, self.home.default_formation
            )
        if (
            self.away_lineup is None
            or self.away_lineup.team.team_id != self.away.team_id
            or self.away_lineup.players_per_team != self.players_per_team
        ):
            self.away_lineup = new_lineup(
                self.away, self.players_per_team, self.away.default_formation
            )


class GameApp:
    def __init__(self) -> None:
        pygame.init()
        info = pygame.display.Info()
        screen_w = info.current_w if info.current_w > 0 else 1280
        screen_h = info.current_h if info.current_h > 0 else 800
        self.scale = max(
            0.55,
            min(1.6, min((screen_w - 60) / theme.WIDTH, (screen_h - 100) / theme.HEIGHT)),
        )
        self.window_size = (int(theme.WIDTH * self.scale), int(theme.HEIGHT * self.scale))
        self.screen = pygame.display.set_mode(self.window_size)
        pygame.display.set_caption("Football SMA - Manager Mode")
        try:
            pygame.display.set_icon(
                pygame.image.load(str(resource_path("assets", "icon.png")))
            )
        except Exception:
            pass
        self.canvas = pygame.Surface((theme.WIDTH, theme.HEIGHT))
        self.clock = pygame.time.Clock()
        self.mouse = (0, 0)
        self.running = True
        self.fade = 255.0
        self.state = GameState(load_teams())
        self.load_settings()
        AUDIO.set_active(self.state.sound_enabled)
        self.stack: list[Screen] = []
        self.show(MainMenuScreen(self))

    def load_settings(self) -> None:
        path = SAVE_DIR / "settings.json"
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.state.camera = data.get("camera", self.state.camera)
            self.state.show_labels = bool(data.get("show_labels", True))
            self.state.sound_enabled = bool(data.get("sound_enabled", True))
            self.state.sim_speed = float(data.get("sim_speed", self.state.sim_speed))
            AUDIO.set_active(self.state.sound_enabled)
        except Exception:
            pass

    def save_settings(self) -> None:
        SAVE_DIR.mkdir(exist_ok=True)
        (SAVE_DIR / "settings.json").write_text(
            json.dumps(
                {
                    "camera": self.state.camera,
                    "show_labels": self.state.show_labels,
                    "sound_enabled": self.state.sound_enabled,
                    "sim_speed": self.state.sim_speed,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    def show(self, screen: "Screen") -> None:
        self.stack = [screen]
        self.fade = 255.0

    def push(self, screen: "Screen") -> None:
        self.stack.append(screen)
        self.fade = 255.0

    def pop(self) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
            self.fade = 255.0
        else:
            self.show(MainMenuScreen(self))

    def to_main(self) -> None:
        AUDIO.stop_crowd()
        self.show(MainMenuScreen(self))

    def _map_event(self, event: pygame.event.Event):
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            data = dict(event.dict)
            if "pos" in data:
                data["pos"] = (
                    int(data["pos"][0] / self.scale),
                    int(data["pos"][1] / self.scale),
                )
            return pygame.event.Event(event.type, data)
        return event

    def run(self) -> None:
        while self.running:
            dt = min(0.05, self.clock.tick(60) / 1000.0)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                    continue
                mapped = self._map_event(event)
                if mapped.type == pygame.MOUSEMOTION:
                    self.mouse = mapped.pos
                if self.stack:
                    self.stack[-1].handle_event(mapped)
            if self.stack:
                self.stack[-1].update(dt)
                self.stack[-1].draw(self.canvas)
            if self.fade > 0:
                overlay = pygame.Surface((theme.WIDTH, theme.HEIGHT), pygame.SRCALPHA)
                overlay.fill((0, 0, 0, int(max(0, min(255, self.fade)))))
                self.canvas.blit(overlay, (0, 0))
                self.fade = max(0.0, self.fade - 900 * dt)
            pygame.transform.scale(self.canvas, self.window_size, self.screen)
            pygame.display.flip()
        pygame.quit()


class Screen:
    def __init__(self, app: GameApp) -> None:
        self.app = app

    @property
    def state(self) -> GameState:
        return self.app.state

    def handle_event(self, event: pygame.event.Event) -> None:
        pass

    def update(self, dt: float) -> None:
        pass

    def draw(self, surface: pygame.Surface) -> None:
        pass


# ---------------------------------------------------------------- shared art
def draw_team_card(
    surface: pygame.Surface,
    team: TeamData,
    rect: pygame.Rect,
    mouse: tuple[int, int],
    marker: str = "",
) -> None:
    hover = rect.collidepoint(mouse)
    theme.panel(
        surface,
        rect,
        fill=theme.PANEL_ALT if hover else theme.PANEL,
        border=theme.ORANGE if hover else theme.BORDER,
        radius=12,
    )
    theme.shield(surface, team, (rect.x + 32, rect.y + 38), 44)
    name = team.name
    font = theme.font(15, True)
    while name and font.size(name)[0] > rect.width - 92:
        name = name[:-1]
    if name != team.name:
        name = name[:-2] + ".." if len(name) > 2 else name
    theme.text(surface, name, (rect.x + 62, rect.y + 12), 15, theme.TEXT, True)
    theme.text(surface, team.city, (rect.x + 62, rect.y + 32), 11, theme.TEXT_DIM)
    theme.chip(
        surface,
        pygame.Rect(rect.x + 62, rect.y + 50, 72, 18),
        team.tier.upper(),
        theme.TEAM_TIER_COLORS.get(team.tier, theme.TEXT_DIM),
        10,
    )
    theme.text(surface, str(team.overall), (rect.right - 16, rect.y + 20), 28, theme.ORANGE, True, "topright")
    theme.text(surface, "OVR", (rect.right - 16, rect.y + 52), 10, theme.TEXT_MUTED, True, "topright")
    if marker:
        theme.chip(
            surface,
            pygame.Rect(rect.x + 62, rect.y + 72, 64, 18),
            marker,
            theme.ORANGE,
            10,
        )
    labels = (("ATT", team.attack), ("MID", team.midfield), ("DEF", team.defence))
    y = rect.y + 98
    for label, value in labels:
        theme.text(surface, label, (rect.x + 16, y), 10, theme.TEXT_DIM, True)
        theme.bar(
            surface,
            pygame.Rect(rect.x + 52, y + 2, rect.width - 92, 6),
            value,
            team.primary_color,
        )
        theme.text(surface, str(value), (rect.right - 16, y - 1), 10, theme.TEXT, False, "topright")
        y += 19
    theme.text(surface, team.default_formation, (rect.x + 16, rect.bottom - 24), 8, theme.TEXT_MUTED)


def draw_section_title(surface: pygame.Surface, title: str, subtitle: str = "") -> None:
    theme.display_text(
        surface, title, (44, 24), 28, theme.TEXT, shadow=theme.PIXEL_SHADOW
    )
    pygame.draw.rect(surface, theme.ORANGE, (44, 62, 118, 5))
    pygame.draw.rect(surface, theme.GOLD, (44, 62, 40, 5))
    if subtitle:
        theme.text(surface, subtitle, (46, 76), 14, theme.TEXT_DIM)


def draw_pixel_trophy(
    surface: pygame.Surface,
    center: tuple[int, int],
    size: int,
    color: tuple[int, int, int] = theme.GOLD,
) -> None:
    """A small blocky trophy for the main menu, drawn with pixels only."""
    u = max(1, size // 16)
    cx, cy = center

    def block(x: int, y: int, w: int, h: int, fill) -> None:
        pygame.draw.rect(
            surface, fill, (cx + (x - 8) * u, cy + (y - 8) * u, w * u, h * u)
        )

    dark = theme._darken(color, 0.34)
    light = theme._lighten(color, 0.50)
    # Handles.
    block(2, 3, 2, 4, dark)
    block(12, 3, 2, 4, dark)
    block(3, 2, 2, 2, color)
    block(11, 2, 2, 2, color)
    # Cup.
    block(4, 2, 8, 2, color)
    block(4, 4, 8, 4, color)
    block(5, 8, 6, 2, dark)
    block(5, 3, 2, 2, light)
    # Stem and base.
    block(7, 10, 2, 2, color)
    block(5, 12, 6, 2, dark)
    block(4, 14, 8, 2, color)
    block(4, 15, 2, 1, light)
    # Star on the cup.
    block(7, 4, 2, 2, theme.WHITE)
    block(8, 3, 1, 1, theme.WHITE)


# ---------------------------------------------------------------- main menu
class MainMenuScreen(Screen):
    def __init__(self, app: GameApp) -> None:
        super().__init__(app)
        self.buttons = [
            Button(pygame.Rect(76, 280, 300, 56), "PLAY MATCH", self.play, primary=True, size=22),
            Button(pygame.Rect(76, 350, 300, 48), "TEAMS", self.teams),
            Button(pygame.Rect(76, 410, 300, 48), "SETTINGS", self.settings),
            Button(pygame.Rect(76, 470, 300, 48), "CREDITS", self.credits),
            Button(pygame.Rect(76, 530, 300, 48), "QUIT", self.quit_game, danger=True),
        ]

    def play(self) -> None:
        self.app.push(TeamSelectScreen(self.app, reset=True))

    def teams(self) -> None:
        self.app.push(TeamsScreen(self.app))

    def settings(self) -> None:
        self.app.push(SettingsScreen(self.app))

    def credits(self) -> None:
        self.app.push(CreditsScreen(self.app))

    def quit_game(self) -> None:
        self.app.running = False

    def handle_event(self, event: pygame.event.Event) -> None:
        for button in self.buttons:
            button.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        # Left menu panel: pixel frame around the action buttons.
        menu = pygame.Rect(44, 236, 356, 388)
        theme.panel(surface, menu, fill=theme.PANEL, border=theme.BORDER_LIGHT)
        theme.text(surface, "MAIN MENU", (menu.x + 18, menu.y + 14), 11, theme.LIME, True)
        pygame.draw.rect(
            surface, theme.ORANGE, (menu.x + 18, menu.y + 34, 84, 4)
        )

        # Hero panel with a pixel trophy and the game title.
        hero = pygame.Rect(442, 78, 792, 566)
        theme.panel(surface, hero, fill=theme.PANEL, border=theme.BORDER)
        theme.draw_pitch_lines(surface, hero.inflate(-44, -44), alpha=42)
        draw_pixel_trophy(
            surface, (hero.centerx, hero.y + 58), 92, theme.GOLD
        )
        theme.display_text(
            surface,
            "FOOTBALL",
            (hero.centerx, hero.y + 118),
            56,
            theme.TEXT,
            "midtop",
        )
        theme.display_text(
            surface,
            "SMA",
            (hero.centerx, hero.y + 182),
            88,
            theme.ORANGE,
            "midtop",
        )
        pygame.draw.rect(
            surface, theme.GOLD, (hero.centerx - 96, hero.y + 286, 192, 5)
        )
        theme.text(
            surface,
            "MANAGER MODE",
            (hero.centerx, hero.y + 306),
            18,
            theme.LIME,
            True,
            "midtop",
            shadow=theme.PIXEL_SHADOW,
        )
        theme.text(
            surface,
            "Ten clubs. Fifteen players. Your call from the bench.",
            (hero.centerx, hero.y + 340),
            14,
            theme.TEXT_DIM,
            False,
            "midtop",
        )
        # Decorative shields.
        for index, team in enumerate(self.state.teams[:5]):
            theme.shield(surface, team, (hero.x + 100 + index * 150, hero.y + 444), 72)
        theme.text(surface, "BUILD 1.0", (44, 650), 11, theme.TEXT_MUTED, True)
        theme.text(
            surface,
            "Pixel art: Retro Football Kit - Leckie Pixel Studio",
            (44, 670),
            10,
            theme.TEXT_MUTED,
        )
        theme.text(
            surface,
            "CREATED BY SESENA  -  github.com/sesena0u0",
            (surface.get_width() - 44, 650),
            11,
            theme.TEXT_DIM,
            True,
            "topright",
        )
        for button in self.buttons:
            button.draw(surface, self.app.mouse)


# ------------------------------------------------------------- team select
class TeamSelectScreen(Screen):
    def __init__(self, app: GameApp, reset: bool = False) -> None:
        super().__init__(app)
        if reset:
            self.state.reset_selection()
        self.stage = 0 if self.state.home is None else 1
        self.back = Button(pygame.Rect(40, 646, 150, 44), "BACK", self.app.pop)
        self.random = Button(pygame.Rect(210, 646, 170, 44), "RANDOM", self.pick_random)
        self.cards: list[tuple[pygame.Rect, TeamData]] = []
        self._layout_cards()

    def _layout_cards(self) -> None:
        self.cards = []
        x0, y0 = 40, 150
        gap_x, gap_y = 244, 238
        for index, team in enumerate(self.state.teams):
            col, row = index % 5, index // 5
            rect = pygame.Rect(x0 + col * gap_x, y0 + row * gap_y, 224, 220)
            self.cards.append((rect, team))

    def pick_random(self) -> None:
        teams = list(self.state.teams)
        random.shuffle(teams)
        if self.stage == 0:
            self.state.home = teams[0]
            self.stage = 1
        else:
            for team in teams:
                if self.state.home is not None and team.team_id != self.state.home.team_id:
                    self.choose(team)
                    return

    def choose(self, team: TeamData) -> None:
        if self.stage == 0:
            self.state.home = team
            self.stage = 1
            AUDIO.click()
            return
        if self.state.home is not None and team.team_id == self.state.home.team_id:
            return
        self.state.away = team
        self.state.ensure_lineups()
        AUDIO.click()
        self.app.push(MatchSetupScreen(self.app))

    def handle_event(self, event: pygame.event.Event) -> None:
        self.back.handle_event(event)
        self.random.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.pop()
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for rect, team in self.cards:
                if rect.collidepoint(event.pos):
                    self.choose(team)
                    return

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        title = "SELECT YOUR TEAM" if self.stage == 0 else "SELECT OPPONENT"
        draw_section_title(
            surface,
            title,
            "Home side" if self.stage == 0 else f"Home: {self.state.home.name if self.state.home else ''}",
        )
        if self.state.home is not None:
            theme.shield(surface, self.state.home, (1120, 52), 54)
            theme.text(surface, self.state.home.short_name, (1170, 34), 18, theme.TEXT, True)
            theme.text(surface, "HOME", (1170, 56), 11, theme.TEXT_DIM, True)
        for rect, team in self.cards:
            marker = ""
            if self.state.home and team.team_id == self.state.home.team_id:
                marker = "HOME"
            draw_team_card(surface, team, rect, self.app.mouse, marker)
        self.back.draw(surface, self.app.mouse)
        self.random.draw(surface, self.app.mouse)


# ------------------------------------------------------------- match set-up
class MatchSetupScreen(Screen):
    SIZES = list(range(5, 12))
    HALVES = [2, 3, 4, 5, 6, 8, 10]
    SPEEDS = [1.0, 2.0, 4.0]
    CAMERAS = ["follow", "full"]

    def __init__(self, app: GameApp) -> None:
        super().__init__(app)
        self.state.ensure_lineups()
        self.back = Button(pygame.Rect(40, 646, 150, 44), "BACK", self.app.pop)
        self.continue_btn = Button(
            pygame.Rect(1090, 646, 150, 44), "LINEUP", self.continue_to_lineup, primary=True
        )
        self.rows = [
            ("PLAYERS PER TEAM", self.SIZES, lambda: self.state.players_per_team, self.set_size, lambda v: f"{v} v {v}"),
            ("HALF LENGTH", self.HALVES, lambda: self.state.half_minutes, self.set_half, lambda v: f"{v} MIN"),
            ("SIM SPEED", self.SPEEDS, lambda: self.state.sim_speed, self.set_speed, lambda v: f"{v:g}x"),
            ("DEFAULT CAMERA", self.CAMERAS, lambda: self.state.camera, self.set_camera, lambda v: str(v).upper()),
        ]
        self.row_rects: list[pygame.Rect] = []

    def set_size(self, value: int) -> None:
        self.state.players_per_team = value
        self.state.home_lineup = None
        self.state.away_lineup = None
        self.state.ensure_lineups()

    def set_half(self, value: int) -> None:
        self.state.half_minutes = value

    def set_difficulty(self, value: str) -> None:
        self.state.difficulty = value

    def set_speed(self, value: float) -> None:
        self.state.sim_speed = value

    def set_camera(self, value: str) -> None:
        self.state.camera = value

    def continue_to_lineup(self) -> None:
        self.state.ensure_lineups()
        self.app.push(SquadScreen(self.app))

    def handle_event(self, event: pygame.event.Event) -> None:
        self.back.handle_event(event)
        self.continue_btn.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.pop()
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for index, rect in enumerate(self.row_rects):
                if not rect.collidepoint(event.pos):
                    continue
                label, options, getter, setter, _ = self.rows[index]
                current = getter()
                try:
                    position = options.index(current)
                except ValueError:
                    position = 0
                if event.pos[0] < rect.centerx:
                    position = (position - 1) % len(options)
                else:
                    position = (position + 1) % len(options)
                setter(options[position])
                AUDIO.click()

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        draw_section_title(surface, "MATCH SETUP", "Friendly - manager mode")
        home, away = self.state.home, self.state.away
        if home and away:
            panel = pygame.Rect(40, 96, 1200, 86)
            theme.panel(surface, panel, fill=theme.PANEL_ALT, border=theme.BORDER, radius=12)
            theme.shield(surface, home, (96, 139), 58)
            theme.text(surface, home.name, (140, 108), 22, theme.TEXT, True)
            theme.text(surface, f"OVR {home.overall}   {home.default_formation}", (140, 140), 13, theme.TEXT_DIM)
            theme.text(surface, "VS", (640, 128), 24, theme.ORANGE, True, "center")
            theme.shield(surface, away, (1192, 139), 58)
            theme.text(surface, away.name, (1150, 108), 22, theme.TEXT, True, "topright")
            theme.text(surface, f"OVR {away.overall}   {away.default_formation}", (1150, 140), 13, theme.TEXT_DIM, False, "topright")
        self.row_rects = []
        y = 214
        for label, options, getter, setter, formatter in self.rows:
            rect = pygame.Rect(40, y, 1200, 56)
            self.row_rects.append(rect)
            theme.panel(surface, rect, fill=theme.PANEL, border=theme.BORDER, radius=8)
            theme.text(surface, label, (rect.x + 24, rect.y + 16), 17, theme.TEXT, True)
            value = formatter(getter())
            theme.text(surface, value, (rect.centerx, rect.y + 14), 22, theme.ORANGE, True, "midtop")
            theme.text(surface, "<", (rect.centerx - 120, rect.y + 16), 18, theme.TEXT_DIM, True)
            theme.text(surface, ">", (rect.centerx + 104, rect.y + 16), 18, theme.TEXT_DIM, True)
            y += 70
        theme.text(
            surface,
            f"{self.state.players_per_team * 2} players - 2 x {self.state.half_minutes} real minutes - 45:00 match clock per half",
            (44, 590),
            14,
            theme.TEXT_DIM,
        )
        theme.text(
            surface,
            "Formations, bench and starting XI are set on the next screen.",
            (44, 612),
            12,
            theme.TEXT_MUTED,
        )
        self.back.draw(surface, self.app.mouse)
        self.continue_btn.draw(surface, self.app.mouse)


# ---------------------------------------------------------------- squad
class SquadScreen(Screen):
    def __init__(
        self,
        app: GameApp,
        lineup: Lineup | None = None,
        *,
        lineups: dict[str, Lineup] | None = None,
        allow_tabs: bool = True,
        team_key: str = "Red",
        title: str = "LINEUP",
        on_continue=None,
        unavailable: set[str] | None = None,
        unavailable_by_team: dict[str, set[str]] | None = None,
    ) -> None:
        super().__init__(app)
        self.state.ensure_lineups()
        self.override = lineup
        self.overrides = dict(lineups or {})
        self.allow_tabs = allow_tabs
        self.team_key = team_key
        self.title_text = title
        self.on_continue_cb = on_continue
        self.unavailable = set(unavailable or ())
        self.unavailable_by_team = {
            key: set(value) for key, value in (unavailable_by_team or {}).items()
        }
        self.selected: str | None = None
        self.second: str | None = None
        self.error = ""
        self.drag_player: str | None = None
        self.drag_slot: int | None = None
        self.drag_start: tuple[int, int] | None = None
        self.drag_moved = False
        self.drag_preview: tuple[float, float] | None = None
        self.pitch_rect = pygame.Rect(40, 150, 620, 470)
        self.tab_home = Button(pygame.Rect(44, 96, 150, 38), "HOME", lambda: self.switch_team("Red"), selected=True)
        self.tab_away = Button(pygame.Rect(202, 96, 150, 38), "AWAY", lambda: self.switch_team("Blue"))
        self.prev_formation = Button(pygame.Rect(500, 96, 38, 38), "<", lambda: self.cycle_formation(-1))
        self.next_formation = Button(pygame.Rect(742, 96, 38, 38), ">", lambda: self.cycle_formation(1))
        self.auto_btn = Button(pygame.Rect(800, 96, 110, 38), "AUTO", self.auto_lineup)
        self.switch_btn = Button(pygame.Rect(920, 96, 120, 38), "SWITCH", self.do_switch, primary=True, enabled=False)
        self.role_buttons: dict[str, Button] = {}
        for index, role in enumerate(("GK", "DEF", "MID", "FWD")):
            self.role_buttons[role] = Button(
                pygame.Rect(760 + index * 104, 198, 96, 26),
                role,
                lambda role=role: self.change_role(role),
                size=10,
            )
        self.back = Button(pygame.Rect(40, 646, 150, 44), "BACK", self.app.pop)
        self.continue_btn = Button(
            pygame.Rect(1050, 646, 190, 44),
            "APPLY CHANGES" if on_continue is not None else "CONTINUE",
            self.continue_to_next,
            primary=True,
        )
        self.slot_rects: dict[int, pygame.Rect] = {}
        self.player_rects: dict[str, pygame.Rect] = {}

    @property
    def lineup(self) -> Lineup:
        if self.team_key in self.overrides:
            return self.overrides[self.team_key]
        if self.override is not None:
            return self.override
        if self.team_key == "Red" and self.state.home_lineup is not None:
            return self.state.home_lineup
        if self.team_key == "Blue" and self.state.away_lineup is not None:
            return self.state.away_lineup
        raise RuntimeError("lineup missing")

    def unavailable_for(self, team_key: str) -> set[str]:
        if team_key in self.unavailable_by_team:
            return self.unavailable_by_team[team_key]
        return self.unavailable

    def switch_team(self, team_key: str) -> None:
        if not self.allow_tabs:
            return
        self.team_key = team_key
        self.selected = None
        self.second = None
        self.error = ""
        self.tab_home.selected = team_key == "Red"
        self.tab_away.selected = team_key == "Blue"

    def cycle_formation(self, delta: int) -> None:
        options = list(formations_for(self.state.players_per_team))
        current = self.lineup.formation_name
        index = (options.index(current) + delta) % len(options)
        self.lineup.set_formation(options[index])
        self.lineup.auto()
        self.selected = None
        self.second = None

    def auto_lineup(self) -> None:
        self.lineup.auto()
        self.lineup.positions.clear()
        self.selected = None
        self.second = None
        self.error = ""

    def do_switch(self) -> None:
        if self.selected is None or self.second is None:
            self.error = "Select a first player and a second player."
            return
        if (
            self.selected not in self.lineup.starter_ids
            and self.second not in self.lineup.starter_ids
        ):
            self.error = "At least one of the two players must be a starter."
            return
        self.lineup.swap_players(self.selected, self.second)
        self.selected = None
        self.second = None
        self.error = ""

    def _current_slot_index(self) -> int | None:
        if self.selected is None:
            return None
        try:
            return self.lineup.starter_ids.index(self.selected)
        except ValueError:
            return None

    def _refresh_role_buttons(self) -> None:
        lineup = self.lineup
        index = self._current_slot_index()
        current_role = lineup.slots[index].role if index is not None else None
        player = (
            lineup.team.player(self.selected) if self.selected is not None else None
        )
        is_keeper = player is not None and "GK" in player.positions
        available = {slot.role for slot in lineup.slots}
        for role, button in self.role_buttons.items():
            if player is None:
                button.enabled = False
                button.selected = False
            elif role == "GK":
                button.enabled = is_keeper and "GK" in available
                button.selected = current_role == "GK"
            else:
                button.enabled = (not is_keeper) and role in available
                button.selected = current_role == role

    def change_role(self, role: str) -> None:
        """Move the selected player into the nearest slot with this role."""
        if self.selected is None:
            return
        lineup = self.lineup
        player = lineup.team.player(self.selected)
        if role == "GK" and "GK" not in player.positions:
            self.error = "Only a goalkeeper can take the GK role."
            return
        if role != "GK" and "GK" in player.positions:
            self.error = "The goalkeeper role is locked."
            return
        targets = [
            index
            for index, slot in enumerate(lineup.slots)
            if slot.role == role
        ]
        if not targets:
            self.error = f"No {role} slot in this formation."
            return
        current = self._current_slot_index()
        if current in targets:
            return
        if current is not None:
            current_pos = lineup.slot_position(current)
            target = min(
                targets,
                key=lambda index: (
                    lineup.slot_position(index)[0] - current_pos[0]
                )
                ** 2
                + (
                    lineup.slot_position(index)[1] - current_pos[1]
                )
                ** 2,
            )
        else:
            target = targets[0]
        occupant = lineup.slot_player(target)
        if occupant is None:
            lineup.assign(target, self.selected)
        elif occupant.player_id != self.selected:
            lineup.swap_players(self.selected, occupant.player_id)
        self.second = None
        self.error = ""
        self._refresh_role_buttons()

    def continue_to_next(self) -> None:
        if self.on_continue_cb is not None:
            error = self.on_continue_cb(self.team_key, self.lineup)
            if error:
                self.error = error
                return
            self.app.pop()
            return
        self.app.push(PreMatchScreen(self.app))

    def _norm(self, pos: tuple[int, int]) -> tuple[float, float]:
        x = (pos[0] - self.pitch_rect.x - 26) / max(1, self.pitch_rect.width - 52)
        y = (pos[1] - self.pitch_rect.y - 22) / max(1, self.pitch_rect.height - 44)
        return (max(0.02, min(0.98, x)), max(0.05, min(0.95, y)))

    def _player_at(self, pos: tuple[int, int]) -> str | None:
        for player_id, rect in self.player_rects.items():
            if rect.collidepoint(pos):
                return player_id
        return None

    def _slot_at(self, pos: tuple[int, int]) -> int | None:
        for index, rect in self.slot_rects.items():
            if rect.collidepoint(pos):
                return index
        return None

    def _select(self, player_id: str) -> None:
        if self.selected == player_id:
            self.selected = None
            self.second = None
        elif self.selected is None:
            self.selected = player_id
        elif self.second is None:
            self.second = player_id
        else:
            self.selected = player_id
            self.second = None
        self.error = ""

    def _click_slot(self, index: int) -> None:
        player = self.lineup.slot_player(index)
        if player is None:
            if self.selected is not None:
                self.lineup.assign(index, self.selected)
                self.selected = None
                self.second = None
                self.error = ""
            return
        self._select(player.player_id)

    def handle_event(self, event: pygame.event.Event) -> None:
        self._refresh_role_buttons()
        buttons = [self.prev_formation, self.next_formation, self.auto_btn, self.back, self.continue_btn]
        buttons += list(self.role_buttons.values())
        if self.allow_tabs:
            buttons += [self.tab_home, self.tab_away]
        if self.selected is not None and self.second is not None:
            buttons.append(self.switch_btn)
        for button in buttons:
            button.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.pop()
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            player_id = self._player_at(event.pos)
            if player_id is not None:
                self.drag_player = player_id
                self.drag_start = event.pos
                self.drag_moved = False
                return
            slot_index = self._slot_at(event.pos)
            if slot_index is not None:
                self.drag_slot = slot_index
                self.drag_start = event.pos
                self.drag_moved = False
                self.drag_preview = self.lineup.slot_position(slot_index)
                return
        elif event.type == pygame.MOUSEMOTION:
            if self.drag_start is not None:
                dx = event.pos[0] - self.drag_start[0]
                dy = event.pos[1] - self.drag_start[1]
                if abs(dx) + abs(dy) > 6:
                    self.drag_moved = True
                if self.drag_slot is not None:
                    self.drag_preview = self._norm(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.drag_player is not None:
                if self.drag_moved:
                    slot_index = self._slot_at(event.pos)
                    if slot_index is not None:
                        self.lineup.assign(slot_index, self.drag_player)
                        self.selected = None
                        self.second = None
                        self.error = ""
                else:
                    self._select(self.drag_player)
            elif self.drag_slot is not None:
                if self.drag_moved:
                    x, y = self._norm(event.pos)
                    self.lineup.set_slot_position(self.drag_slot, x, y)
                    self.error = ""
                else:
                    self._click_slot(self.drag_slot)
            self.drag_player = None
            self.drag_slot = None
            self.drag_start = None
            self.drag_moved = False
            self.drag_preview = None

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        team = self.lineup.team
        draw_section_title(
            surface,
            f"{self.title_text}  -  {team.name}",
            "Drag a player to a slot. Select a player, then use ROLE (GK/DEF/MID/FWD). Select two players, then SWITCH."
            if self.on_continue_cb is None
            else "Prepare changes now; select a player, choose a ROLE, or swap two players. Applied at the next goal or half time.",
        )
        theme.shield(surface, team, (1170, 56), 46)
        if self.allow_tabs:
            self.tab_home.draw(surface, self.app.mouse)
            self.tab_away.draw(surface, self.app.mouse)
        theme.text(surface, self.lineup.formation_name, (640, 104), 24, theme.ORANGE, True, "center")
        theme.text(surface, f"OVR {self.lineup.overall}", (640, 132), 12, theme.TEXT_DIM, False, "center")
        self.prev_formation.draw(surface, self.app.mouse)
        self.next_formation.draw(surface, self.app.mouse)
        self.auto_btn.draw(surface, self.app.mouse)
        self.switch_btn.enabled = self.selected is not None and self.second is not None
        if self.switch_btn.enabled:
            self.switch_btn.draw(surface, self.app.mouse)

        pitch = self.pitch_rect
        theme.panel(surface, pitch, fill=theme.PITCH_DEEP, border=theme.BORDER, radius=10)
        theme.draw_pitch_lines(surface, pitch.inflate(-16, -16), alpha=80)
        self.slot_rects = {}
        for index, slot in enumerate(self.lineup.slots):
            norm = (
                self.drag_preview
                if self.drag_slot == index and self.drag_preview is not None
                else self.lineup.slot_position(index)
            )
            cx = pitch.x + 26 + int(norm[0] * (pitch.width - 52))
            cy = pitch.y + 22 + int(norm[1] * (pitch.height - 44))
            rect = pygame.Rect(cx - 27, cy - 27, 54, 54)
            self.slot_rects[index] = rect
            player = self.lineup.slot_player(index)
            if player is None:
                color = theme.TEXT_MUTED
                label = slot.role
            else:
                level = compatibility(player, slot.role)
                color = theme.LIME if level == "natural" else theme.YELLOW if level == "ok" else theme.RED
                label = f"{player.number}"
            first = player is not None and self.selected == player.player_id
            second = player is not None and self.second == player.player_id
            outline = theme.ORANGE if first else theme.LIME if second else color
            pygame.draw.circle(surface, (12, 30, 22), rect.center, 25)
            pygame.draw.circle(surface, outline, rect.center, 25, 3 if (first or second) else 2)
            theme.text(surface, label, (rect.centerx, rect.centery - 6), 15, theme.TEXT, True, "center")
            theme.text(surface, slot.role, (rect.centerx, rect.centery + 12), 9, color, True, "center")
            if player is not None:
                theme.text(surface, player.name.split()[-1], (rect.centerx, rect.bottom + 2), 9, theme.TEXT_DIM, False, "midtop")

        panel = pygame.Rect(686, 150, 554, 470)
        theme.panel(surface, panel, fill=theme.PANEL, border=theme.BORDER, radius=10)
        theme.text(surface, "SQUAD", (panel.x + 18, panel.y + 12), 16, theme.TEXT, True)
        theme.text(surface, "STARTERS", (panel.x + 18, panel.y + 34), 10, theme.LIME, True)
        theme.text(surface, "BENCH", (panel.right - 18, panel.y + 34), 10, theme.TEXT_DIM, True, "topright")
        self._refresh_role_buttons()
        theme.text(surface, "ROLE", (panel.x + 18, panel.y + 56), 10, theme.TEXT_MUTED, True)
        for button in self.role_buttons.values():
            button.draw(surface, self.app.mouse)
        self.player_rects = {}
        y = panel.y + 86
        for player in self.lineup.team.players:
            if player.player_id in self.unavailable_for(self.team_key):
                continue
            row = pygame.Rect(panel.x + 10, y, panel.width - 20, 23)
            self.player_rects[player.player_id] = row
            first = player.player_id == self.selected
            second = player.player_id == self.second
            if first or second:
                pygame.draw.rect(surface, theme.PANEL_LIGHT if first else ((92, 74, 30) if second else theme.PANEL_ALT), row)
            starter = player.player_id in self.lineup.starter_ids
            if starter:
                slot_index = self.lineup.starter_ids.index(player.player_id)
                status = self.lineup.slots[slot_index].role
                status_color = theme.LIME
            else:
                status = "SUB"
                status_color = theme.TEXT_MUTED
            theme.text(surface, f"{player.number:>2}", (row.x + 4, row.y + 3), 13, theme.TEXT_MUTED, True)
            theme.text(surface, player.name, (row.x + 34, row.y + 2), 14, theme.TEXT)
            theme.text(surface, "/".join(player.positions), (row.x + 270, row.y + 3), 11, theme.TEXT_DIM)
            theme.text(surface, str(player.overall), (row.right - 76, row.y + 2), 14, theme.ORANGE, True, "topright")
            theme.text(surface, status, (row.right - 8, row.y + 3), 10, status_color, True, "topright")
            y += 25
        warnings = self.lineup.warnings()
        if self.error:
            theme.text(surface, self.error, (44, 630), 13, theme.RED, True)
        elif warnings:
            theme.text(surface, warnings[0], (44, 630), 12, theme.YELLOW, True)
        elif self.on_continue_cb is not None:
            theme.text(surface, "Pending changes: applied at the next goal or half time.", (44, 630), 12, theme.TEXT_DIM)
        else:
            theme.text(surface, "Drag players or slots, or select two players and press SWITCH.", (44, 630), 12, theme.TEXT_DIM)
        self.back.draw(surface, self.app.mouse)
        self.continue_btn.draw(surface, self.app.mouse)


# --------------------------------------------------------------- pre-match
class PreMatchScreen(Screen):
    def __init__(self, app: GameApp) -> None:
        super().__init__(app)
        self.state.ensure_lineups()
        self.back = Button(pygame.Rect(40, 646, 150, 44), "BACK", self.app.pop)
        self.kickoff = Button(
            pygame.Rect(1080, 646, 160, 44), "KICK OFF", self.start_match, primary=True
        )

    def start_match(self) -> None:
        if self.state.home is None or self.state.away is None:
            return
        if self.state.home_lineup is None or self.state.away_lineup is None:
            self.state.ensure_lineups()
        settings = MatchSettings(
            home=self.state.home,
            away=self.state.away,
            home_lineup=self.state.home_lineup,
            away_lineup=self.state.away_lineup,
            players_per_team=self.state.players_per_team,
            half_minutes=self.state.half_minutes,
            difficulty=self.state.difficulty,
            sim_speed=self.state.sim_speed,
            camera=self.state.camera,
            seed=random.randint(1, 999_999),
        )
        session = MatchSession(settings)
        self.app.push(MatchScreen(self.app, session))

    def handle_event(self, event: pygame.event.Event) -> None:
        self.back.handle_event(event)
        self.kickoff.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.pop()

    def draw_lineup(self, surface: pygame.Surface, lineup: Lineup, rect: pygame.Rect, reverse: bool = False) -> None:
        team = lineup.team
        theme.panel(surface, rect, fill=theme.PANEL, border=theme.BORDER, radius=12)
        theme.shield(surface, team, (rect.x + 48, rect.y + 46), 52)
        theme.text(surface, team.name, (rect.x + 84, rect.y + 20), 20, theme.TEXT, True)
        theme.text(surface, f"{lineup.formation_name}   OVR {lineup.overall}", (rect.x + 84, rect.y + 46), 13, theme.TEXT_DIM)
        y = rect.y + 88
        starters = list(zip(lineup.slots, lineup.starters))
        for slot, player in starters:
            theme.text(surface, f"{player.number:>2}", (rect.x + 20, y), 12, theme.TEXT_MUTED, True)
            theme.text(surface, player.name, (rect.x + 48, y - 1), 13, theme.TEXT)
            theme.text(surface, slot.role, (rect.right - 24, y), 10, theme.TEXT_DIM, True, "topright")
            y += 27
        theme.text(surface, f"BENCH {len(lineup.bench)}", (rect.x + 20, rect.bottom - 28), 11, theme.TEXT_DIM, True)

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        draw_section_title(surface, "PRE-MATCH", "Team sheets - kick off when you are ready")
        home, away = self.state.home, self.state.away
        if home is None or away is None or self.state.home_lineup is None or self.state.away_lineup is None:
            return
        left = pygame.Rect(40, 106, 550, 510)
        right = pygame.Rect(690, 106, 550, 510)
        self.draw_lineup(surface, self.state.home_lineup, left)
        self.draw_lineup(surface, self.state.away_lineup, right)
        theme.text(surface, "VS", (640, 340), 24, theme.ORANGE, True, "center")
        theme.text(surface, home.stadium.upper(), (640, 376), 11, theme.TEXT_DIM, False, "center")
        theme.text(surface, f"{self.state.players_per_team} v {self.state.players_per_team}", (640, 402), 14, theme.TEXT, True, "center")
        theme.text(surface, f"{self.state.half_minutes} min halves", (640, 424), 11, theme.TEXT_DIM, False, "center")
        theme.text(surface, "Let the players take the pitch.", (640, 622), 14, theme.TEXT_DIM, False, "center")
        self.back.draw(surface, self.app.mouse)
        self.kickoff.draw(surface, self.app.mouse)


#  match
class MatchScreen(Screen):
    def __init__(self, app: GameApp, session: MatchSession) -> None:
        super().__init__(app)
        self.session = session
        self.renderer = MatchRenderer(session)
        self.renderer.show_labels = self.state.show_labels
        self.stats_overlay = False
        self.subs_overlay = False
        self.message = ""
        self.sub_out: str | None = None
        self.sub_in: str | None = None
        self.sub_rects: dict[tuple[str, str], pygame.Rect] = {}
        self._prev_state = self.session.state
        self._prev_shots = 0
        self._prev_passes = 0
        self._prev_duels = 0
        AUDIO.start_crowd()

        self.resume_btn = Button(pygame.Rect(490, 286, 300, 44), "RESUME", self.resume, primary=True)
        self.pause_subs_btn = Button(pygame.Rect(490, 338, 300, 40), "SUBSTITUTIONS", self.open_subs)
        self.pause_stats_btn = Button(pygame.Rect(490, 384, 300, 40), "STATISTICS", self.toggle_stats)
        self.pause_cam_btn = Button(pygame.Rect(490, 430, 300, 40), "CAMERA", self.toggle_camera)
        self.pause_quit_btn = Button(pygame.Rect(490, 476, 300, 40), "QUIT MATCH", self.quit_match, danger=True)
        self.halftime_continue_btn = Button(pygame.Rect(520, 470, 240, 46), "CONTINUE", self.continue_halftime, primary=True)
        self.halftime_subs_btn = Button(pygame.Rect(520, 520, 240, 38), "SUBSTITUTIONS", self.open_subs)
        self.halftime_stats_btn = Button(pygame.Rect(520, 562, 240, 38), "STATISTICS", self.toggle_stats)
        self.fulltime_rematch_btn = Button(pygame.Rect(490, 500, 300, 44), "REMATCH", self.rematch, primary=True)
        self.fulltime_teams_btn = Button(pygame.Rect(490, 550, 300, 40), "CHANGE TEAMS", self.change_teams)
        self.fulltime_menu_btn = Button(pygame.Rect(490, 596, 300, 40), "MAIN MENU", self.quit_match)
        self.subs_back_btn = Button(pygame.Rect(860, 604, 160, 38), "BACK", self.close_subs)
        self.subs_confirm_btn = Button(pygame.Rect(1050, 604, 190, 38), "MAKE CHANGE", self.make_sub, primary=True)
        self.stats_back_btn = Button(pygame.Rect(560, 624, 160, 38), "BACK", self.toggle_stats)

    # ------------------------------------------------------------- controls
    def resume(self) -> None:
        self.session.resume()

    def continue_halftime(self) -> None:
        self.session.continue_halftime()

    def toggle_camera(self) -> None:
        self.renderer.toggle_camera()
        self.state.camera = self.renderer.mode
        self.session.settings.camera = self.renderer.mode

    def toggle_labels(self) -> None:
        self.state.show_labels = not self.state.show_labels
        self.renderer.show_labels = self.state.show_labels

    def toggle_stats(self) -> None:
        if self.subs_overlay:
            return
        self.stats_overlay = not self.stats_overlay

    def open_subs(self) -> None:
        if self.session.state not in (STATE_PAUSED, STATE_HALFTIME):
            return
        self.subs_overlay = False
        self.stats_overlay = False
        home = copy.deepcopy(
            self.session.pending_lineups.get(
                "Red", self.session.settings.home_lineup
            )
        )
        away = copy.deepcopy(
            self.session.pending_lineups.get(
                "Blue", self.session.settings.away_lineup
            )
        )
        self.app.push(
            SquadScreen(
                self.app,
                lineups={"Red": home, "Blue": away},
                allow_tabs=True,
                team_key="Red",
                title="SUBSTITUTIONS",
                on_continue=self._queue_lineup,
                unavailable_by_team={
                    "Red": set(self.session.subbed_out["Red"]),
                    "Blue": set(self.session.subbed_out["Blue"]),
                },
            )
        )

    def _queue_lineup(self, team_key: str, draft: Lineup) -> str | None:
        return self.session.queue_lineup(team_key, draft)

    def close_subs(self) -> None:
        self.subs_overlay = False

    def quit_match(self) -> None:
        AUDIO.stop_crowd()
        self.app.to_main()

    def change_teams(self) -> None:
        AUDIO.stop_crowd()
        self.app.show(TeamSelectScreen(self.app, reset=True))

    def rematch(self) -> None:
        settings = MatchSettings(
            home=self.session.home_team,
            away=self.session.away_team,
            home_lineup=self.session.settings.home_lineup,
            away_lineup=self.session.settings.away_lineup,
            players_per_team=self.session.settings.players_per_team,
            half_minutes=self.session.settings.half_minutes,
            difficulty=self.session.settings.difficulty,
            sim_speed=self.session.settings.sim_speed,
            camera=self.session.settings.camera,
            seed=random.randint(1, 999_999),
        )
        self.app.stack[-1] = MatchScreen(self.app, MatchSession(settings))
        self.app.fade = 255.0

    def make_sub(self) -> None:
        if self.sub_out is None or self.sub_in is None:
            self.message = "Select a starter and a bench player."
            return
        error = self.session.substitute("Red", self.sub_out, self.sub_in)
        if error:
            self.message = error
            return
        self.sub_out = None
        self.sub_in = None
        self.message = "Substitution completed."

    # ---------------------------------------------------------------- event
    def handle_event(self, event: pygame.event.Event) -> None:
        if self.subs_overlay:
            for button in (self.subs_back_btn, self.subs_confirm_btn):
                button.handle_event(event)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.close_subs()
                return
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                for (kind, player_id), rect in self.sub_rects.items():
                    if not rect.collidepoint(event.pos):
                        continue
                    if kind == "starter":
                        self.sub_out = player_id
                    else:
                        self.sub_in = player_id
                    self.message = ""
                    return
            return

        if self.stats_overlay:
            self.stats_back_btn.handle_event(event)
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_TAB):
                self.stats_overlay = False
            return

        if self.session.state == STATE_PAUSED:
            for button in (self.resume_btn, self.pause_subs_btn, self.pause_stats_btn, self.pause_cam_btn, self.pause_quit_btn):
                button.handle_event(event)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.session.resume()
            return

        if self.session.state == STATE_HALFTIME:
            for button in (self.halftime_continue_btn, self.halftime_subs_btn, self.halftime_stats_btn):
                button.handle_event(event)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                self.continue_halftime()
            return

        if self.session.state == STATE_FULLTIME:
            for button in (self.fulltime_rematch_btn, self.fulltime_teams_btn, self.fulltime_menu_btn):
                button.handle_event(event)
            return

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.session.pause()
            elif event.key == pygame.K_TAB:
                self.toggle_stats()
            elif event.key == pygame.K_c:
                self.toggle_camera()
            elif event.key == pygame.K_i:
                self.toggle_labels()
            elif event.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                self.renderer.change_zoom(0.08)
            elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self.renderer.change_zoom(-0.08)
            elif event.key == pygame.K_f:
                speeds = [1.0, 2.0, 4.0]
                index = speeds.index(self.session.settings.sim_speed) if self.session.settings.sim_speed in speeds else 0
                self.session.settings.sim_speed = speeds[(index + 1) % len(speeds)]
                self.state.sim_speed = self.session.settings.sim_speed
            elif event.key == pygame.K_SPACE:
                self._advance_whistle()
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._advance_whistle()

    def _advance_whistle(self) -> None:
        if self.session.state == STATE_PRE_KICKOFF:
            AUDIO.whistle()
            self.session.start_kickoff()
        elif self.session.state == STATE_CELEBRATION:
            self.session.skip_celebration()

    def update(self, dt: float) -> None:
        self.session.update(dt)
        self.renderer.show_labels = self.state.show_labels
        state = self.session.state
        if state != self._prev_state:
            if state == STATE_CELEBRATION:
                AUDIO.goal()
            elif state == STATE_HALFTIME:
                AUDIO.whistle_long()
            elif state == STATE_FULLTIME:
                AUDIO.play("fulltime", 0.65)
            self._prev_state = state
        if state == STATE_PLAYING:
            stats = self.session.model.stats
            shots = int(stats.get("shots", 0))
            passes = int(stats.get("passes_attempted", 0))
            duels = int(stats.get("duels", 0))
            if shots > self._prev_shots:
                AUDIO.play("kick", 0.7)
            elif passes > self._prev_passes:
                AUDIO.play("pass", 0.35)
            if duels > self._prev_duels:
                AUDIO.play("tackle", 0.2)
            self._prev_shots = shots
            self._prev_passes = passes
            self._prev_duels = duels

    # ---------------------------------------------------------------- draw
    def _dim(self, surface: pygame.Surface, alpha: int = 160) -> None:
        overlay = pygame.Surface((theme.WIDTH, theme.HEIGHT), pygame.SRCALPHA)
        overlay.fill((3, 8, 12, alpha))
        surface.blit(overlay, (0, 0))

    def draw(self, surface: pygame.Surface) -> None:
        self.renderer.draw(surface)
        if self.stats_overlay:
            self.draw_stats(surface)
            return
        if self.subs_overlay:
            self.draw_subs(surface)
            return
        if self.session.state == STATE_PAUSED:
            self.draw_pause(surface)
        elif self.session.state == STATE_HALFTIME:
            self.draw_halftime(surface)
        elif self.session.state == STATE_FULLTIME:
            self.draw_fulltime(surface)
        else:
            theme.text(
                surface,
                "ESC pause   TAB stats   C camera   I names   F speed   +/- zoom",
                (theme.WIDTH // 2, theme.HEIGHT - 18),
                12,
                theme.TEXT_MUTED,
                False,
                "center",
            )

    def draw_pause(self, surface: pygame.Surface) -> None:
        self._dim(surface, 165)
        rect = pygame.Rect(430, 160, 420, 390)
        theme.panel(surface, rect, fill=theme.PANEL, border=theme.ORANGE, radius=14)
        theme.display_text(surface, "PAUSED", (rect.centerx, rect.y + 34), 30, theme.TEXT, "center")
        theme.text(surface, "The clock is stopped.", (rect.centerx, rect.y + 68), 13, theme.TEXT_DIM, False, "center")
        if self.session.has_pending_lineup():
            theme.text(
                surface,
                "Pending lineup changes apply at the next goal or half time.",
                (rect.centerx, rect.y + 90),
                11,
                theme.YELLOW,
                True,
                "center",
            )
        for button in (self.resume_btn, self.pause_subs_btn, self.pause_stats_btn, self.pause_cam_btn, self.pause_quit_btn):
            button.draw(surface, self.app.mouse)

    def draw_halftime(self, surface: pygame.Surface) -> None:
        self._dim(surface, 170)
        rect = pygame.Rect(280, 70, 720, 580)
        theme.panel(surface, rect, fill=theme.PANEL, border=theme.ORANGE, radius=14)
        theme.display_text(surface, "HALF TIME", (rect.centerx, rect.y + 28), 34, theme.TEXT, "center")
        theme.text(
            surface,
            f"{self.session.home_team.short_name}  {self.session.score['Red']} - {self.session.score['Blue']}  {self.session.away_team.short_name}",
            (rect.centerx, rect.y + 76),
            24,
            theme.ORANGE,
            True,
            "center",
        )
        self._draw_stats_rows(surface, pygame.Rect(rect.x + 40, rect.y + 122, rect.width - 80, 240))
        self.halftime_continue_btn.rect = pygame.Rect(520, 470, 240, 44)
        self.halftime_subs_btn.rect = pygame.Rect(520, 522, 240, 38)
        self.halftime_stats_btn.rect = pygame.Rect(520, 568, 240, 38)
        for button in (self.halftime_continue_btn, self.halftime_subs_btn, self.halftime_stats_btn):
            button.draw(surface, self.app.mouse)

    def draw_fulltime(self, surface: pygame.Surface) -> None:
        self._dim(surface, 175)
        rect = pygame.Rect(340, 30, 600, 650)
        theme.panel(surface, rect, fill=theme.PANEL, border=theme.ORANGE, radius=14)
        theme.display_text(surface, "FULL TIME", (rect.centerx, rect.y + 24), 34, theme.TEXT, "center")
        theme.text(
            surface,
            f"{self.session.home_team.short_name}  {self.session.score['Red']} - {self.session.score['Blue']}  {self.session.away_team.short_name}",
            (rect.centerx, rect.y + 72),
            26,
            theme.ORANGE,
            True,
            "center",
        )
        goals = self.session.goal_log()
        y = rect.y + 112
        if not goals:
            theme.text(surface, "No goals - a tactical stalemate.", (rect.centerx, y), 14, theme.TEXT_DIM, False, "center")
        for goal in goals[-3:]:
            theme.text(
                surface,
                f"{goal['minute']}'  {goal['scorer']}  ({goal['team']})",
                (rect.centerx, y),
                13,
                theme.TEXT,
                False,
                "center",
            )
            y += 20
        self._draw_stats_rows(surface, pygame.Rect(rect.x + 34, rect.y + 200, rect.width - 68, 240))
        self.fulltime_rematch_btn.rect = pygame.Rect(490, 500, 300, 42)
        self.fulltime_teams_btn.rect = pygame.Rect(490, 550, 300, 38)
        self.fulltime_menu_btn.rect = pygame.Rect(490, 596, 300, 38)
        for button in (self.fulltime_rematch_btn, self.fulltime_teams_btn, self.fulltime_menu_btn):
            button.draw(surface, self.app.mouse)

    def draw_stats(self, surface: pygame.Surface) -> None:
        self._dim(surface, 175)
        rect = pygame.Rect(240, 100, 800, 500)
        theme.panel(surface, rect, fill=theme.PANEL, border=theme.BORDER_LIGHT, radius=14)
        theme.display_text(surface, "MATCH STATISTICS", (rect.centerx, rect.y + 26), 22, theme.TEXT, "center")
        self._draw_stats_rows(surface, pygame.Rect(rect.x + 46, rect.y + 76, rect.width - 92, 300))
        self.stats_back_btn.rect = pygame.Rect(560, rect.bottom - 58, 160, 38)
        self.stats_back_btn.draw(surface, self.app.mouse)

    def _draw_stats_rows(self, surface: pygame.Surface, rect: pygame.Rect) -> None:
        stats = self.session.stats()
        home, away = self.session.home_team, self.session.away_team
        y = rect.y
        theme.text(surface, home.short_name, (rect.x, y), 14, theme.RED, True)
        theme.text(surface, away.short_name, (rect.right, y), 14, theme.BLUE, True, "topright")
        theme.text(surface, "MATCH TOTAL", (rect.centerx, y), 10, theme.TEXT_MUTED, True, "midtop")
        y += 24
        red = stats.get("possession_red", 50)
        blue = stats.get("possession_blue", 50)
        theme.text(surface, f"{red:.0f}%", (rect.x, y), 18, theme.TEXT, True)
        theme.text(surface, f"{blue:.0f}%", (rect.right, y), 18, theme.TEXT, True, "topright")
        theme.bar(
            surface,
            pygame.Rect(rect.x + 74, y + 6, rect.width - 148, 8),
            red,
            theme.RED,
            back=theme.BLUE,
        )
        y += 32
        rows = [
            ("GOALS", f"{stats.get('score_red', 0)} - {stats.get('score_blue', 0)}"),
            ("SHOTS", stats.get("shots", 0)),
            ("ON TARGET", stats.get("shots_on_target", 0)),
            ("EXPECTED GOALS", f"{stats.get('xg', 0):.2f}"),
            ("PASSES", f"{stats.get('passes_completed', 0)}/{stats.get('passes_attempted', stats.get('passes', 0))}"),
            ("TACKLES", stats.get("tackles", 0)),
            ("SAVES", stats.get("saves", 0)),
            ("DUELS", stats.get("duels", 0)),
        ]
        for label, value in rows:
            theme.text(surface, str(value), (rect.centerx, y), 16, theme.TEXT, True, "midtop")
            theme.text(surface, label, (rect.x, y + 3), 11, theme.TEXT_DIM, True)
            pygame.draw.line(surface, theme.BORDER, (rect.x, y + 20), (rect.right, y + 20), 1)
            y += 23

    def draw_subs(self, surface: pygame.Surface) -> None:
        self._dim(surface, 180)
        rect = pygame.Rect(120, 76, 1040, 580)
        theme.panel(surface, rect, fill=theme.PANEL, border=theme.BORDER_LIGHT, radius=14)
        theme.display_text(surface, "SUBSTITUTIONS", (rect.x + 26, rect.y + 20), 22, theme.TEXT)
        theme.text(
            surface,
            f"HOME TEAM  -  {self.session.subs_used['Red']}/5 used  -  select a starter, then a bench player",
            (rect.x + 26, rect.y + 52),
            13,
            theme.TEXT_DIM,
        )
        lineup = self.session.settings.home_lineup
        left = pygame.Rect(rect.x + 24, rect.y + 88, 470, 450)
        right = pygame.Rect(rect.x + 526, rect.y + 88, 490, 450)
        theme.text(surface, "STARTING XI", (left.x, left.y), 14, theme.LIME, True)
        theme.text(surface, "BENCH", (right.x, right.y), 14, theme.TEXT_DIM, True)
        self.sub_rects = {}
        y = left.y + 28
        for player in lineup.starters:
            row = pygame.Rect(left.x, y, left.width, 30)
            self.sub_rects[("starter", player.player_id)] = row
            selected = self.sub_out == player.player_id
            pygame.draw.rect(surface, theme.PANEL_LIGHT if selected else theme.PANEL_ALT, row)
            theme.text(surface, f"{player.number:>2}", (row.x + 6, row.y + 5), 13, theme.TEXT_MUTED, True)
            theme.text(surface, player.name, (row.x + 36, row.y + 4), 14, theme.TEXT)
            theme.text(surface, "/".join(player.positions), (row.right - 8, row.y + 6), 10, theme.TEXT_DIM, True, "topright")
            y += 32
        y = right.y + 28
        for player in self.session.available_bench("Red"):
            row = pygame.Rect(right.x, y, right.width, 30)
            self.sub_rects[("bench", player.player_id)] = row
            selected = self.sub_in == player.player_id
            pygame.draw.rect(surface, theme.PANEL_LIGHT if selected else theme.PANEL_ALT, row)
            theme.text(surface, f"{player.number:>2}", (row.x + 6, row.y + 5), 13, theme.TEXT_MUTED, True)
            theme.text(surface, player.name, (row.x + 36, row.y + 4), 14, theme.TEXT)
            theme.text(surface, "/".join(player.positions), (row.right - 8, row.y + 6), 10, theme.TEXT_DIM, True, "topright")
            y += 32
        if self.sub_out and self.sub_in:
            theme.text(
                surface,
                f"{self.session.settings.home_lineup.team.player(self.sub_out).name}  ->  {self.session.settings.home_lineup.team.player(self.sub_in).name}",
                (rect.x + 26, rect.y + 540),
                13,
                theme.ORANGE,
                True,
            )
        if self.message:
            theme.text(surface, self.message, (rect.x + 26, rect.y + 562), 12, theme.YELLOW, True)
        self.subs_back_btn.rect = pygame.Rect(760, 604, 160, 38)
        self.subs_confirm_btn.rect = pygame.Rect(930, 604, 190, 38)
        self.subs_back_btn.draw(surface, self.app.mouse)
        self.subs_confirm_btn.draw(surface, self.app.mouse)


# --------------------------------------------------------------- teams page
class TeamsScreen(Screen):
    def __init__(self, app: GameApp) -> None:
        super().__init__(app)
        self.back = Button(pygame.Rect(40, 646, 150, 44), "BACK", self.app.pop)
        self.selected: TeamData | None = None

    def handle_event(self, event: pygame.event.Event) -> None:
        self.back.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.selected is not None:
                self.selected = None
            else:
                self.app.pop()
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.selected is not None:
                if event.pos[0] > 1000 or event.pos[1] > 630:
                    self.selected = None
                return
            self.selected = self.team_at(event.pos)

    def team_at(self, pos: tuple[int, int]) -> TeamData | None:
        for index, team in enumerate(self.state.teams):
            col, row = index % 5, index // 5
            rect = pygame.Rect(40 + col * 244, 140 + row * 238, 224, 220)
            if rect.collidepoint(pos):
                return team
        return None

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        draw_section_title(surface, "TEAMS", "Ten fictional clubs - 15 players each")
        for index, team in enumerate(self.state.teams):
            col, row = index % 5, index // 5
            rect = pygame.Rect(40 + col * 244, 140 + row * 238, 224, 220)
            draw_team_card(surface, team, rect, self.app.mouse)
        self.back.draw(surface, self.app.mouse)
        if self.selected is not None:
            self._draw_detail(surface, self.selected)

    def _draw_detail(self, surface: pygame.Surface, team: TeamData) -> None:
        overlay = pygame.Surface((theme.WIDTH, theme.HEIGHT), pygame.SRCALPHA)
        overlay.fill((2, 8, 12, 215))
        surface.blit(overlay, (0, 0))
        rect = pygame.Rect(120, 50, 1040, 620)
        theme.panel(surface, rect, fill=theme.PANEL, border=theme.ORANGE, radius=14)
        theme.shield(surface, team, (rect.x + 70, rect.y + 70), 74)
        theme.text(surface, team.name, (rect.x + 130, rect.y + 30), 30, theme.TEXT, True)
        theme.text(surface, f"{team.city}  -  {team.stadium}", (rect.x + 132, rect.y + 70), 13, theme.TEXT_DIM)
        theme.text(surface, f"OVR {team.overall}   ATT {team.attack}   MID {team.midfield}   DEF {team.defence}", (rect.x + 132, rect.y + 94), 14, theme.ORANGE, True)
        theme.text(surface, team.style, (rect.x + 132, rect.y + 118), 12, theme.TEXT_DIM)
        y = rect.y + 160
        for index, player in enumerate(team.players):
            col = index // 8
            row = index % 8
            x = rect.x + 30 + col * 330
            py = y + row * 44
            theme.text(surface, f"{player.number:>2}", (x, py), 13, theme.TEXT_MUTED, True)
            theme.text(surface, player.name, (x + 34, py - 2), 14, theme.TEXT)
            theme.text(surface, "/".join(player.positions), (x + 34, py + 16), 10, theme.TEXT_DIM)
            theme.text(surface, str(player.overall), (x + 300, py - 2), 16, theme.ORANGE, True, "topright")
        theme.text(surface, "Click outside the panel to close.", (rect.centerx, rect.bottom - 24), 11, theme.TEXT_MUTED, False, "center")


# ---------------------------------------------------------------- settings
class SettingsScreen(Screen):
    def __init__(self, app: GameApp) -> None:
        super().__init__(app)
        self.back = Button(pygame.Rect(40, 646, 150, 44), "BACK", self.save_and_back)
        self.rows = [
            ("CAMERA", "follow", ["follow", "full"]),
            ("PLAYER LABELS", True, [True, False]),
            ("SIM SPEED", 1.0, [1.0, 2.0, 4.0]),
            ("SOUND FX", True, [True, False]),
        ]
        self.row_rects: list[pygame.Rect] = []

    def save_and_back(self) -> None:
        self.app.save_settings()
        self.app.pop()

    def handle_event(self, event: pygame.event.Event) -> None:
        self.back.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.save_and_back()
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for index, rect in enumerate(self.row_rects):
                if not rect.collidepoint(event.pos):
                    continue
                label, value, options = self.rows[index]
                position = options.index(value)
                if event.pos[0] < rect.centerx:
                    position = (position - 1) % len(options)
                else:
                    position = (position + 1) % len(options)
                new_value = options[position]
                if index == 0:
                    self.state.camera = new_value
                elif index == 1:
                    self.state.show_labels = new_value
                elif index == 2:
                    self.state.sim_speed = new_value
                else:
                    self.state.sound_enabled = new_value
                    AUDIO.set_active(new_value)
                AUDIO.click()

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        draw_section_title(surface, "SETTINGS", "Preferences are saved on exit")
        values = [self.state.camera, self.state.show_labels, self.state.sim_speed, self.state.sound_enabled]
        self.row_rects = []
        y = 200
        for index, (label, _, options) in enumerate(self.rows):
            rect = pygame.Rect(240, y, 800, 58)
            self.row_rects.append(rect)
            theme.panel(surface, rect, fill=theme.PANEL, border=theme.BORDER, radius=8)
            theme.text(surface, label, (rect.x + 24, rect.y + 16), 17, theme.TEXT, True)
            value = values[index]
            shown = f"{value:g}x" if isinstance(value, float) else str(value).upper() if isinstance(value, str) else "ON" if value else "OFF"
            theme.text(surface, shown, (rect.centerx, rect.y + 14), 22, theme.ORANGE, True, "midtop")
            theme.text(surface, "<", (rect.centerx - 120, rect.y + 16), 18, theme.TEXT_DIM, True)
            theme.text(surface, ">", (rect.centerx + 104, rect.y + 16), 18, theme.TEXT_DIM, True)
            y += 76
        self.back.draw(surface, self.app.mouse)


class CreditsScreen(Screen):
    def __init__(self, app: GameApp) -> None:
        super().__init__(app)
        self.back = Button(pygame.Rect(40, 646, 150, 44), "BACK", self.app.pop)

    def handle_event(self, event: pygame.event.Event) -> None:
        self.back.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.pop()

    def draw(self, surface: pygame.Surface) -> None:
        theme.background(surface)
        panel = pygame.Rect(170, 100, 940, 520)
        theme.panel(surface, panel, fill=(8, 22, 34), border=theme.BORDER, radius=10)
        draw_section_title(surface, "CREDITS", "Football SMA - Manager Mode")
        lines = [
            ("CREATED BY", "Sesena"),
            ("GITHUB", "github.com/sesena0u0"),
            ("GAME", "Python - Mesa 3.3 - pygame 2.6"),
            ("SIMULATION", "Multi-agent football: reactive, BDI, planning, communication, Q-learning"),
            ("PIXEL ART", "Retro Football Kit - Leckie Pixel Studio (free sample)"),
            ("SOUND", "Pixabay Content License"),
            ("LICENCE", "Assets may be used in games; do not redistribute the asset files."),
        ]
        y = 116
        for title, value in lines:
            theme.text(surface, title, (220, y), 13, theme.ORANGE, True)
            theme.text(surface, value, (220, y + 22), 15, theme.TEXT)
            y += 56
        theme.text(surface, "Thanks for playing.", (220, 580), 18, theme.TEXT_DIM)
        self.back.draw(surface, self.app.mouse)


def run_game() -> None:
    GameApp().run()


__all__ = ["GameApp", "GameState", "run_game"]

