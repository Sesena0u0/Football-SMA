"""Habillage pixel art du rendu (assets ``apixelkit``).

Le terrain reste dessiné par :mod:`football_sma.viewer`.  Ce module ne gère que
les sprites des joueurs, du gardien et du ballon.

Les feuilles sont fournies avec des métadonnées JSON (taille de frame et lignes
d'animations).  Le fond du pack ``ol0`` (20, 26, 28) est retiré par flood-fill
depuis les bords afin de ne pas percer les zones sombres internes du sprite.

Si le pack est absent ou illisible, ``SpriteBank.available`` vaut ``False`` et
le viewer conserve ses formes vectorielles de secours.
"""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path

import pygame

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "apixelkit"
BACKGROUND = (20, 26, 28)

# Palette du pack : maillot bleu -> maillot rouge.
KIT_RED = {
    (22, 52, 110): (122, 20, 38),
    (47, 98, 196): (196, 40, 58),
    (106, 162, 240): (240, 90, 90),
}
# Maillot du gardien jaune -> version bleue pour l'équipe Blue.
KEEPER_BLUE = {
    (138, 106, 16): (22, 52, 110),
    (224, 184, 28): (47, 98, 196),
    (255, 240, 112): (106, 162, 240),
}
BLUE_SHADES = ((22, 52, 110), (47, 98, 196), (106, 162, 240))
KEEPER_SHADES = ((138, 106, 16), (224, 184, 28), (255, 240, 112))


def _rgb(value: str | tuple[int, int, int]) -> tuple[int, int, int]:
    if isinstance(value, tuple):
        return value
    text = value.strip().lstrip("#")
    return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4))


def _shade_map(base: tuple[tuple[int, int, int], ...], target: tuple[str, ...]) -> dict[tuple[int, int, int], tuple[int, int, int]]:
    return {source: _rgb(color) for source, color in zip(base, target)}


def _keeper_map(color: str) -> dict[tuple[int, int, int], tuple[int, int, int]]:
    primary = _rgb(color)
    dark = tuple(max(0, int(channel * 0.45)) for channel in primary)
    light = tuple(min(255, int(channel + (255 - channel) * 0.55)) for channel in primary)
    return {
        KEEPER_SHADES[0]: dark,
        KEEPER_SHADES[1]: primary,
        KEEPER_SHADES[2]: light,
    }

PLAYER_ROWS = {
    "idle_down": (0, 2),
    "idle_up": (1, 2),
    "idle_left": (2, 2),
    "idle_right": (3, 2),
    "run_down": (4, 4),
    "run_up": (5, 4),
    "run_left": (6, 4),
    "run_right": (7, 4),
    "kick_down": (8, 3),
    "kick_up": (9, 3),
    "kick_left": (10, 3),
    "kick_right": (11, 3),
    "tackle_down": (12, 3),
    "tackle_up": (13, 3),
    "tackle_left": (14, 3),
    "tackle_right": (15, 3),
    "celebrate": (16, 4),
}
KEEPER_ROWS = {
    "idle_down": (0, 2),
    "idle_up": (1, 2),
    "idle_left": (2, 2),
    "idle_right": (3, 2),
    "run_down": (4, 4),
    "run_up": (5, 4),
    "run_left": (6, 4),
    "run_right": (7, 4),
    "dive_left": (8, 3),
    "dive_right": (9, 3),
    "catch": (10, 2),
    "celebrate": (11, 4),
}


def direction_from_velocity(
    vx: float, vy: float, fallback: str = "down"
) -> str:
    """Direction cardinale dominante d'un vecteur vitesse."""
    if abs(vx) < 1e-6 and abs(vy) < 1e-6:
        return fallback
    if abs(vx) >= abs(vy):
        return "right" if vx > 0 else "left"
    return "down" if vy > 0 else "up"


def _clear_background(surface: pygame.Surface) -> None:
    """Rend transparent le fond extérieur, sans percer l'intérieur du sprite."""
    width, height = surface.get_size()
    queue: deque[tuple[int, int]] = deque()
    seen: set[tuple[int, int]] = set()

    for x in range(width):
        queue.append((x, 0))
        queue.append((x, height - 1))
    for y in range(height):
        queue.append((0, y))
        queue.append((width - 1, y))

    while queue:
        x, y = queue.popleft()
        if (x, y) in seen:
            continue
        if not (0 <= x < width and 0 <= y < height):
            continue
        seen.add((x, y))
        color = surface.get_at((x, y))
        if (color.r, color.g, color.b) != BACKGROUND:
            continue
        surface.set_at((x, y), (0, 0, 0, 0))
        queue.append((x + 1, y))
        queue.append((x - 1, y))
        queue.append((x, y + 1))
        queue.append((x, y - 1))


def _recolour(surface: pygame.Surface, mapping: dict[tuple[int, int, int], tuple[int, int, int]]) -> pygame.Surface:
    """Échange des couleurs exactes de la palette (préserve l'ombrage)."""
    out = surface.copy()
    width, height = out.get_size()
    for x in range(width):
        for y in range(height):
            color = out.get_at((x, y))
            new = mapping.get((color.r, color.g, color.b))
            if new is not None:
                out.set_at((x, y), (new[0], new[1], new[2], color.a))
    return out


def _load_rows(meta_path: Path, default: dict[str, tuple[int, int]]) -> dict[str, tuple[int, int]]:
    if not meta_path.exists():
        return dict(default)
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    rows: dict[str, tuple[int, int]] = {}
    for name, info in data.get("rows", {}).items():
        rows[name] = (int(info["row"]), int(info["frames"]))
    return rows or dict(default)


class _Sheet:
    def __init__(
        self,
        image: pygame.Surface,
        frame_w: int,
        frame_h: int,
        rows: dict[str, tuple[int, int]],
    ) -> None:
        self.image = image
        self.frame_w = frame_w
        self.frame_h = frame_h
        self.rows = rows

    def frame_at(self, row: int, index: int) -> pygame.Surface:
        rect = pygame.Rect(
            index * self.frame_w,
            row * self.frame_h,
            self.frame_w,
            self.frame_h,
        )
        return self.image.subsurface(rect).copy()

    def recoloured(self, mapping: dict[tuple[int, int, int], tuple[int, int, int]]) -> "_Sheet":
        return _Sheet(
            _recolour(self.image, mapping),
            self.frame_w,
            self.frame_h,
            self.rows,
        )


class SpriteBank:
    """Charge et met en cache les frames du pack pixel art."""

    def __init__(
        self,
        asset_dir: Path | None = None,
        player_palettes: dict[str, tuple[str, ...]] | None = None,
        keeper_colors: dict[str, str] | None = None,
    ) -> None:
        self.asset_dir = Path(asset_dir) if asset_dir is not None else ASSET_DIR
        self.player_palettes = player_palettes or {}
        self.keeper_colors = keeper_colors or {}
        self.available = False
        self.error = ""
        self._cache: dict[tuple[object, ...], pygame.Surface] = {}

        try:
            self.sheets = self._load_sheets()
            self.ball_frames = self._load_ball()
            self.badge_blue = self._load_badge()
            self.dugout_image = self._load_dugout()
            self.available = True
        except Exception as exc:  # pragma: no cover - dépend du système
            self.error = str(exc)
            self.sheets = {}
            self.ball_frames = []
            self.badge_blue = None
            self.dugout_image = None

    # ----------------------------------------------------------- chargement
    def _load_sheets(self) -> dict[str, _Sheet]:
        root = self.asset_dir
        player_png = root / "players" / "team_blue_tone1_16x16.png"
        player_json = root / "players" / "team_blue_tone1_16x16.json"
        keeper_png = root / "goalkeeper" / "keeper_tone1_16x16.png"
        keeper_json = root / "goalkeeper" / "keeper_tone1_16x16.json"

        player = _load_sheet(player_png, player_json, PLAYER_ROWS, 16, 16)
        keeper = _load_sheet(keeper_png, keeper_json, KEEPER_ROWS, 16, 16)

        blue_shirt = self.player_palettes.get("Blue")
        red_shirt = self.player_palettes.get("Red")
        red_map = KIT_RED if red_shirt is None else _shade_map(BLUE_SHADES, tuple(red_shirt))
        blue_map = {} if blue_shirt is None else _shade_map(BLUE_SHADES, tuple(blue_shirt))

        red_keeper = self.keeper_colors.get("Red")
        blue_keeper = self.keeper_colors.get("Blue")
        red_keeper_map = {} if red_keeper is None else _keeper_map(red_keeper)
        blue_keeper_map = KEEPER_BLUE if blue_keeper is None else _keeper_map(blue_keeper)
        if red_keeper is None:
            red_keeper_map = {}

        return {
            "player:Blue": player.recoloured(blue_map) if blue_map else player,
            "player:Red": player.recoloured(red_map),
            "keeper:Red": keeper.recoloured(red_keeper_map) if red_keeper_map else keeper,
            "keeper:Blue": keeper.recoloured(blue_keeper_map),
        }

    def _load_ball(self) -> list[pygame.Surface]:
        path = self.asset_dir / "ball" / "ball_spin_strip4.png"
        strip = pygame.image.load(str(path)).convert_alpha()
        _clear_background(strip)
        frame_w = max(1, strip.get_width() // 4)
        return [
            strip.subsurface(
                pygame.Rect(index * frame_w, 0, frame_w, strip.get_height())
            ).copy()
            for index in range(4)
        ]

    def _load_badge(self) -> pygame.Surface | None:
        path = self.asset_dir / "hud" / "badge_blue_round.png"
        if not path.exists():
            return None
        badge = pygame.image.load(str(path)).convert_alpha()
        return badge

    def _load_dugout(self) -> pygame.Surface | None:
        """Banc de touche pixel art (PNG transparent, 96 x 40)."""
        path = self.asset_dir / "pitch" / "dugout.png"
        if not path.exists():
            return None
        return pygame.image.load(str(path)).convert_alpha()

    def dugout(self, width: int, height: int) -> pygame.Surface | None:
        if self.dugout_image is None:
            return None
        width = max(1, int(width))
        height = max(1, int(height))
        key = ("dugout", width, height)
        cached = self._cache.get(key)
        if cached is None:
            cached = pygame.transform.scale(self.dugout_image, (width, height))
            self._cache[key] = cached
        return cached

    # --------------------------------------------------------------- frames
    def player_frame(
        self,
        kind: str,
        team: str,
        pose: str,
        direction: str,
        index: int,
        size: int,
        angle: int = 0,
    ) -> pygame.Surface | None:
        if not self.available:
            return None
        sheet = self.sheets.get(f"{kind}:{team}")
        if sheet is None:
            return None
        row_name = self._row_name(sheet, pose, direction)
        row, count = sheet.rows[row_name]
        index = index % max(1, count)
        key = (kind, team, row_name, index, size, angle)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        image = pygame.transform.scale(
            sheet.frame_at(row, index), (max(1, size), max(1, size))
        )
        if angle:
            image = pygame.transform.rotate(image, angle)
        self._cache[key] = image
        return image

    def ball_frame(self, index: int, size: int) -> pygame.Surface | None:
        if not self.available or not self.ball_frames:
            return None
        index = index % len(self.ball_frames)
        key = ("ball", index, size)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        image = pygame.transform.scale(
            self.ball_frames[index], (max(1, size), max(1, size))
        )
        self._cache[key] = image
        return image

    def badge(self, team: str, size: int) -> pygame.Surface | None:
        if self.badge_blue is None:
            return None
        key = ("badge", team, size)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        image = self.badge_blue
        if team == "Red":
            image = _recolour(image, KIT_RED)
        image = pygame.transform.scale(image, (max(1, size), max(1, size)))
        self._cache[key] = image
        return image

    @staticmethod
    def _row_name(sheet: _Sheet, pose: str, direction: str) -> str:
        if pose == "dive":
            name = "dive_right" if direction in ("right", "down") else "dive_left"
        elif pose in ("catch", "celebrate"):
            name = pose
        else:
            name = f"{pose}_{direction}"
        if name in sheet.rows:
            return name
        if pose in sheet.rows:
            return pose
        fallback = f"idle_{direction}"
        if fallback in sheet.rows:
            return fallback
        return next(iter(sheet.rows))


def _load_sheet(
    png: Path,
    meta: Path,
    default_rows: dict[str, tuple[int, int]],
    frame_w: int,
    frame_h: int,
) -> _Sheet:
    image = pygame.image.load(str(png)).convert_alpha()
    _clear_background(image)
    return _Sheet(image, frame_w, frame_h, _load_rows(meta, default_rows))
