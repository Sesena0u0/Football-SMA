"""Match renderer for the new game shell: camera, broadcast HUD, celebrations."""

from __future__ import annotations

import math

import pygame

from ..sprites import SpriteBank, direction_from_velocity
from . import theme
from . import layout
from .session import (
    STATE_CELEBRATION,
    STATE_FULLTIME,
    STATE_HALFTIME,
    STATE_PAUSED,
    STATE_PLAYING,
    STATE_PRE_KICKOFF,
    MatchSession,
)

HUD_HEIGHT = 94

# Messages publicitaires affichés sur les panneaux LED du bord du terrain.
AD_MESSAGES = (
    ("SESENA", (104, 20, 36), (255, 246, 240), (232, 74, 96)),
    ("SESENA", (18, 38, 64), (255, 222, 132), (80, 142, 242)),
    ("FOOTY SMA", (22, 72, 48), (240, 250, 240), (120, 220, 140)),
    ("MESA CUP", (56, 38, 86), (244, 240, 255), (170, 126, 240)),
    ("SESENA", (62, 26, 34), (255, 240, 240), (242, 160, 40)),
    ("PLAY SMART", (18, 54, 64), (228, 250, 250), (80, 204, 220)),
)


class MatchRenderer:
    def __init__(self, session: MatchSession) -> None:
        self.session = session
        self.model = session.model
        self.view_w = theme.WIDTH
        self.view_h = theme.HEIGHT - HUD_HEIGHT
        cfg = self.model.cfg

        # Géométrie du stade : d'abord une bande de pelouse (zone technique,
        # bancs, pubs), puis la piste d'athlétisme ovale autour.
        self.apron_y = cfg.height * 0.11
        self.track_width = cfg.height * 0.11
        # Les lignes droites de la piste doivent dépasser les coins du terrain
        # pour que les virages restent à l'extérieur du gazon et des pubs.
        self.track_inner_x = max(
            cfg.goal_depth + cfg.height * 0.05,
            cfg.height * 0.44,
            cfg.width * 0.05,
        )
        self.track_outer_x = self.track_inner_x + self.track_width
        self.track_outer_y = self.apron_y + self.track_width

        # Cadrage caméra : on cadre le terrain et la zone technique (bancs,
        # pubs), pas toute la piste. La piste reste visible seulement si on
        # dézoome ou lors des plans larges de célébration.
        self.margin_x = max(
            cfg.goal_depth + self.apron_y * 0.22, cfg.width * 0.02
        )
        self.margin_y = max(
            cfg.goal_depth + cfg.height * 0.02, self.apron_y
        )
        self.goal_margin = max(self.margin_x, self.margin_y)
        self.follow_margin_x = self.margin_x + self.track_width * 0.4
        self.follow_margin_y = self.margin_y + self.track_width * 0.4
        self.full_scale = min(
            self.view_w / (cfg.width + 2.0 * self.margin_x),
            self.view_h / (cfg.height + 2.0 * self.margin_y),
        )
        self.mode = session.settings.camera
        self.zoom = 1.0
        self.scale = self.full_scale
        self.cam_x = 0.0
        self.cam_y = 0.0
        self._camera_ready = False
        self.ball_travel = 0.0
        self.prev_ball = tuple(self.model.ball.pos)
        self.facing: dict[int, str] = {}
        self._shadow_cache: dict[tuple[int, int], pygame.Surface] = {}
        self._coach_cache: dict[tuple[str, tuple[int, int, int], int, int], pygame.Surface] = {}
        self._ad_text_cache: dict[tuple[str, int, tuple[int, int, int]], pygame.Surface] = {}
        self.show_labels = True

        home = session.home_team
        away = session.away_team
        self.sprites = SpriteBank(
            player_palettes={
                "Red": home.shirt_colors,
                "Blue": away.shirt_colors,
            },
            keeper_colors={
                "Red": home.colors.get("keeper", "#F5D547"),
                "Blue": away.colors.get("keeper", "#F5D547"),
            },
        )

    # ------------------------------------------------------------- camera
    def toggle_camera(self) -> None:
        self.mode = "full" if self.mode == "follow" else "follow"
        self._camera_ready = False

    def change_zoom(self, delta: float) -> None:
        self.zoom = max(0.55, min(2.4, self.zoom + delta))

    def _clamp_camera(
        self, value: float, world_size: float, view_size: float, margin: float
    ) -> float:
        low = -margin
        high = world_size - view_size + margin
        if high <= low:
            return (world_size - view_size) / 2.0
        return max(low, min(high, value))

    def _celebration_bench_target(self) -> tuple[float, float] | None:
        """Pendant la célébration, la caméra coupe vers le banc qui exulte."""
        if self.session.state != STATE_CELEBRATION:
            return None
        celebration = self.session.celebration
        if celebration is None:
            return None
        total = float(getattr(celebration, "total", 0.0))
        start = 1.6
        # Plan court sur le banc : on revient vite aux joueurs qui célèbrent.
        end = min(2.9, total)
        if not (start <= celebration.elapsed <= end):
            return None
        cfg = self.model.cfg
        cx = cfg.width * (0.235 if celebration.team_key == "Red" else 0.765)
        return (cx, cfg.height + self.apron_y * 0.55)

    def _update_camera(self) -> None:
        cfg = self.model.cfg
        if self.mode == "full":
            self.scale = self.full_scale
            world_w = self.view_w / self.scale
            world_h = self.view_h / self.scale
            target_x = (cfg.width - world_w) / 2.0
            target_y = (cfg.height - world_h) / 2.0
        else:
            self.scale = self.full_scale * 1.55 * self.zoom
            world_w = self.view_w / self.scale
            world_h = self.view_h / self.scale
            bench_target = self._celebration_bench_target()
            if bench_target is not None:
                # Plan « banc de touche » : on montre l'entraîneur qui exulte.
                target = bench_target
                look_x = 0.0
                look_y = 0.0
                self.scale = self.full_scale * 2.1 * self.zoom
                world_w = self.view_w / self.scale
                world_h = self.view_h / self.scale
            else:
                target = self.session.camera_target()
                if target is None:
                    ball = self.model.ball
                    target = (ball.pos[0], ball.pos[1])
                    look_x = ball.velocity[0] * 6.0
                    look_y = ball.velocity[1] * 6.0
                else:
                    look_x = 0.0
                    look_y = 0.0
                    self.scale = self.full_scale * 2.0 * self.zoom
                    world_w = self.view_w / self.scale
                    world_h = self.view_h / self.scale
            target_x = target[0] + look_x - world_w / 2.0
            target_y = target[1] + look_y - world_h / 2.0
        clamp_x = self.margin_x if self.mode == "full" else self.follow_margin_x
        clamp_y = self.margin_y if self.mode == "full" else self.follow_margin_y
        target_x = self._clamp_camera(target_x, cfg.width, world_w, clamp_x)
        target_y = self._clamp_camera(target_y, cfg.height, world_h, clamp_y)
        if not self._camera_ready:
            self.cam_x, self.cam_y = target_x, target_y
            self._camera_ready = True
        else:
            factor = 0.16 if self.session.state == STATE_CELEBRATION else 0.10
            self.cam_x += (target_x - self.cam_x) * factor
            self.cam_y += (target_y - self.cam_y) * factor

    def _p(self, pos: tuple[float, float]) -> tuple[int, int]:
        return (
            int((pos[0] - self.cam_x) * self.scale),
            int((pos[1] - self.cam_y) * self.scale) + HUD_HEIGHT,
        )

    def _r(self, value: float) -> int:
        return max(1, int(value * self.scale))

    def _world_rect(self, x: float, y: float, w: float, h: float) -> pygame.Rect:
        return pygame.Rect(
            int((x - self.cam_x) * self.scale),
            int((y - self.cam_y) * self.scale) + HUD_HEIGHT,
            max(1, int(w * self.scale)),
            max(1, int(h * self.scale)),
        )

    # -------------------------------------------------------------- draw
    def draw(self, surface: pygame.Surface) -> None:
        self._update_camera()
        cfg = self.model.cfg
        surface.fill((14, 38, 24))
        self._draw_pitch(surface, cfg)
        self._draw_ad_boards(surface, cfg)
        self._draw_dugouts(surface, cfg)
        players = list(self.model.players)
        positions = self.session.display_positions()
        ball_pos = self._ball_display_pos(positions)
        entities: list[tuple[float, int, object]] = []
        for player in players:
            pos = positions[player.unique_id] if positions else player.pos
            entities.append((pos[1] + player.radius * 0.4, 1, player))
        entities.append((ball_pos[1] + 6.0, 0, "ball"))
        entities.sort(key=lambda item: (item[0], item[1]))
        # Players and ball sorted by depth; labels are drawn afterwards so they
        # can avoid each other.
        for _, _, entity in entities:
            if entity == "ball":
                self._draw_ball(surface, ball_pos)
            else:
                self._draw_player(surface, entity, positions)
        self._draw_labels(surface, players, positions)
        self._draw_hud(surface)
        if self.session.state == STATE_PRE_KICKOFF:
            self._draw_kickoff(surface)
        if self.session.state == STATE_CELEBRATION:
            self._draw_goal_banner(surface)

    def _draw_pitch(self, surface: pygame.Surface, cfg) -> None:
        self._draw_sideline(surface, cfg)
        field = self._world_rect(0, 0, cfg.width, cfg.height)
        pygame.draw.rect(surface, (34, 139, 34), field)
        # Subtle mowing bands, keeping the current hand-drawn pitch identity.
        band_width = cfg.width / 10.0
        for index in range(1, 10, 2):
            rect = self._world_rect(index * band_width, 0, band_width, cfg.height)
            pygame.draw.rect(surface, (42, 148, 40), rect)
        white = (238, 246, 240)
        line_w = max(2, int(round(2 * self.scale)))
        center_x, center_y = cfg.width / 2.0, cfg.height / 2.0
        pygame.draw.line(surface, white, self._p((center_x, 0)), self._p((center_x, cfg.height)), line_w)
        radius = min(cfg.width, cfg.height) * 0.09
        pygame.draw.circle(surface, white, self._p((center_x, center_y)), max(4, int(radius * self.scale)), line_w)
        pygame.draw.circle(surface, white, self._p((center_x, center_y)), max(2, self._r(4.0)))
        # Nets from the tuned live viewer: they deform with net_impulse.
        self._draw_goal(surface, cfg, -1)
        self._draw_goal(surface, cfg, 1)
        box_w = cfg.width * 0.17
        box_h = cfg.height * 0.44
        pygame.draw.rect(surface, white, self._world_rect(0, center_y - box_h / 2, box_w, box_h), line_w)
        pygame.draw.rect(
            surface,
            white,
            self._world_rect(cfg.width - box_w, center_y - box_h / 2, box_w, box_h),
            line_w,
        )
        small_w = cfg.width * 0.055
        small_h = cfg.height * 0.22
        pygame.draw.rect(surface, white, self._world_rect(0, center_y - small_h / 2, small_w, small_h), line_w)
        pygame.draw.rect(
            surface,
            white,
            self._world_rect(cfg.width - small_w, center_y - small_h / 2, small_w, small_h),
            line_w,
        )
        pygame.draw.circle(surface, white, self._p((cfg.width * 0.11, center_y)), max(1, self._r(3.0)))
        pygame.draw.circle(surface, white, self._p((cfg.width * 0.89, center_y)), max(1, self._r(3.0)))
        pygame.draw.rect(surface, white, field, line_w)

    def _net_deform(self, x: float, y: float, side: int) -> tuple[float, float]:
        model = self.model
        impulse = getattr(model, "net_impulse", 0.0)
        goal_side = getattr(model, "goal_side", None)
        if impulse <= 0.001 or goal_side is None:
            return x, y
        active = (
            side > 0 and model.cfg.opponent_goal_x(goal_side) >= model.cfg.width
        ) or (
            side < 0 and model.cfg.opponent_goal_x(goal_side) <= 0.0
        )
        if not active:
            return x, y
        cfg = model.cfg
        depth = max(cfg.goal_depth, 1.0)
        if side > 0:
            u = (x - cfg.width) / depth
        else:
            u = -x / depth
        u = max(0.0, min(1.0, u))
        bx, by = model.ball.pos
        spread = max(26.0, cfg.goal_width * 0.30)
        dy = (y - by) / spread
        bulge = impulse * math.exp(-(dy * dy)) * (u ** 1.5)
        wave = (
            math.sin(model.net_phase * 0.42 + u * 7.0 + dy * 2.0)
            * 3.0
            * impulse
            * u
        )
        return (
            x + side * bulge * depth * 0.55,
            y + wave + (y - by) * bulge * 0.18,
        )

    def _net_point(self, x: float, y: float, side: int) -> tuple[int, int]:
        wx, wy = self._net_deform(x, y, side)
        return self._p((wx, wy))

    def _draw_goal(self, surface: pygame.Surface, cfg, side: int) -> None:
        """Goal with a deforming net, copied from the live viewer."""
        depth = cfg.goal_depth
        top, bottom = cfg.goal_top, cfg.goal_bottom
        front_x = 0.0 if side < 0 else cfg.width
        back_x = -depth if side < 0 else cfg.width + depth
        net_color = (205, 218, 212)
        frame_color = (248, 248, 248)
        line_w = max(2, int(round(1.4 * self.scale)))
        steps_depth = 7
        steps_width = 12
        for i in range(steps_depth + 1):
            u = i / steps_depth
            x = front_x + side * depth * u
            pygame.draw.line(
                surface,
                net_color,
                self._net_point(x, top, side),
                self._net_point(x, bottom, side),
                1,
            )
        for j in range(steps_width + 1):
            v = j / steps_width
            y = top + (bottom - top) * v
            pygame.draw.line(
                surface,
                net_color,
                self._net_point(front_x, y, side),
                self._net_point(back_x, y, side),
                1,
            )
        pygame.draw.line(
            surface,
            frame_color,
            self._p((front_x, top)),
            self._p((front_x, bottom)),
            line_w + 1,
        )
        pygame.draw.line(
            surface,
            frame_color,
            self._net_point(back_x, top, side),
            self._net_point(back_x, bottom, side),
            line_w,
        )
        pygame.draw.line(
            surface,
            frame_color,
            self._p((front_x, top)),
            self._net_point(back_x, top, side),
            line_w,
        )
        pygame.draw.line(
            surface,
            frame_color,
            self._p((front_x, bottom)),
            self._net_point(back_x, bottom, side),
            line_w,
        )

    # ---------------------------------------------------- banc de touche
    def _draw_sideline(self, surface: pygame.Surface, cfg) -> None:
        """Stade vu du dessus : pelouse périphérique puis piste ovale beige."""
        track_color = (199, 172, 128)
        apron_color = (31, 118, 48)
        curb_color = (150, 124, 86)
        lane_color = (208, 190, 158)

        # Piste extérieure : rectangle arrondi = ovale (stade).
        outer = self._world_rect(
            -self.track_outer_x,
            -self.track_outer_y,
            cfg.width + 2.0 * self.track_outer_x,
            cfg.height + 2.0 * self.track_outer_y,
        )
        radius = max(1, min(outer.w, outer.h) // 2)
        pygame.draw.rect(surface, track_color, outer, border_radius=radius)
        pygame.draw.rect(
            surface,
            (170, 146, 110),
            outer,
            max(1, int(self.scale * 1.6)),
            border_radius=radius,
        )

        # Couloirs : ovales concentriques fins, pas de grille rectangulaire.
        line_w = max(1, int(self.scale * 1.1))
        for index in range(1, 5):
            grow = self.track_width * (index / 5.0)
            lane = self._world_rect(
                -self.track_inner_x - grow,
                -self.apron_y - grow,
                cfg.width + 2.0 * (self.track_inner_x + grow),
                cfg.height + 2.0 * (self.apron_y + grow),
            )
            lane_radius = max(1, min(lane.w, lane.h) // 2)
            pygame.draw.rect(
                surface, lane_color, lane, line_w, border_radius=lane_radius
            )

        # Pelouse intérieure : l'espace entre le terrain et la piste.
        apron = self._world_rect(
            -self.track_inner_x,
            -self.apron_y,
            cfg.width + 2.0 * self.track_inner_x,
            cfg.height + 2.0 * self.apron_y,
        )
        apron_radius = max(1, min(apron.w, apron.h) // 2)
        pygame.draw.rect(
            surface, apron_color, apron, border_radius=apron_radius
        )
        pygame.draw.rect(
            surface, curb_color, apron, line_w, border_radius=apron_radius
        )

    @staticmethod
    def _team_color(team_data, key: str, fallback: tuple[int, int, int]):
        value = team_data.colors.get(key)
        if not value:
            return fallback
        text = str(value).strip().lstrip("#")
        try:
            return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4))
        except ValueError:
            return fallback

    def _coach_surface(
        self,
        team: str,
        accent: tuple[int, int, int],
        size: int,
        frame: int,
    ) -> pygame.Surface:
        """Entraîneur 16×16 en costume, agrandi au plus proche voisin."""
        key = (team, accent, size, frame)
        cached = self._coach_cache.get(key)
        if cached is not None:
            return cached

        pixels = pygame.Surface((16, 16), pygame.SRCALPHA)
        skin = (220, 168, 124)
        skin_dark = (176, 124, 86)
        hair = (48, 36, 30) if team == "Red" else (34, 32, 38)
        suit = (28, 32, 40)
        suit_light = (46, 52, 64)
        shirt = (232, 236, 238)
        shoe = (14, 16, 20)

        def block(x: int, y: int, w: int, h: int, color) -> None:
            pygame.draw.rect(pixels, color, (x, y, w, h))

        if frame == 2:
            # Bras levés (célébration).
            block(2, 2, 2, 7, suit)
            block(12, 2, 2, 7, suit)
            block(2, 0, 2, 2, skin)
            block(12, 0, 2, 2, skin)
        else:
            block(3, 6, 2, 5, suit)
            block(11, 6, 2, 5, suit)
            block(3, 10, 2, 2, skin)
            block(11, 10, 2, 2, skin)

        # Jambes et chaussures.
        block(5, 11, 2, 4, suit)
        block(9, 11, 2, 4, suit)
        block(5, 14, 3, 1, shoe)
        block(8, 14, 3, 1, shoe)

        # Veste, chemise et cravate aux couleurs du club.
        block(5, 5, 6, 7, suit)
        block(5, 5, 6, 1, suit_light)
        block(7, 5, 2, 5, shirt)
        block(7, 6, 1, 3, accent)

        # Tête et cheveux.
        block(6, 1, 4, 4, skin)
        block(6, 1, 4, 1, hair)
        block(6, 2, 1, 1, hair)
        block(9, 2, 1, 1, hair)
        block(7, 3, 1, 1, (34, 30, 28))
        block(9, 3, 1, 1, (34, 30, 28))
        block(7, 5, 2, 1, skin_dark)

        image = pygame.transform.scale(pixels, (max(1, size), max(1, size)))
        self._coach_cache[key] = image
        return image

    def _coach_celebrating(self, team: str) -> bool:
        """Vrai si l'entraîneur de cette équipe doit exulter."""
        info = self.session.celebration_info()
        if (
            self.session.state == STATE_CELEBRATION
            and info is not None
            and info.get("team") == team
        ):
            return True
        # La joie reste visible quelques instants après le retour au jeu.
        events = self.model.goal_events
        if not events:
            return False
        event = events[-1]
        if event.get("team") != team:
            return False
        age = self.model.match_tick - int(event.get("tick", -99999))
        return 0 <= age <= 300

    def _draw_coach(
        self,
        surface: pygame.Surface,
        pos: tuple[float, float],
        team: str,
        accent: tuple[int, int, int],
    ) -> None:
        x, y = self._p(pos)
        size = max(14, int(self._player_size() * 1.15))
        tick = self.model.match_tick
        celebrating = self._coach_celebrating(team)
        if celebrating:
            # Bras levés et petits sauts de joie.
            frame = 2
            bob = -3 if (tick // 5) % 2 else 0
        else:
            frame = (tick // 42 + (0 if team == "Red" else 1)) % 2
            bob = -1 if frame == 1 else 0
        image = self._coach_surface(team, accent, size, frame)
        shadow_w = max(6, int(size * 0.52))
        shadow_h = max(3, int(size * 0.16))
        surface.blit(
            self._shadow(shadow_w, shadow_h),
            (x - shadow_w // 2, y - shadow_h // 2),
        )
        surface.blit(image, image.get_rect(midbottom=(x, y + bob)))

    def _ad_text(
        self, text: str, size: int, color: tuple[int, int, int]
    ) -> pygame.Surface:
        key = (text, size, color)
        cached = self._ad_text_cache.get(key)
        if cached is None:
            cached = theme.font(size, True).render(text, True, color)
            self._ad_text_cache[key] = cached
        return cached

    def _draw_ad_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        index: int,
        now: float,
        horizontal: bool,
    ) -> None:
        name, base, fg, accent = AD_MESSAGES[
            (index + int(now * 1.5)) % len(AD_MESSAGES)
        ]
        pulse = 0.5 + 0.5 * math.sin(now * 2.4 + index * 0.9)
        bg = tuple(
            min(255, int(channel * (0.72 + 0.46 * pulse))) for channel in base
        )
        pygame.draw.rect(surface, bg, rect)
        edge = max(1, rect.h // 8)
        pygame.draw.rect(surface, accent, (rect.x, rect.y, rect.w, edge))
        pygame.draw.rect(
            surface, accent, (rect.x, rect.bottom - edge, rect.w, edge)
        )

        # Balayage lumineux animé, surtout visible sur la pub SESENA.
        if name == "SESENA":
            length = rect.w if horizontal else rect.h
            band = max(2, int(length * 0.16))
            pos = int((now * 110.0 + index * 41.0) % (length + band)) - band
            if horizontal:
                shine = pygame.Rect(rect.x + pos, rect.y, band, rect.h)
            else:
                shine = pygame.Rect(rect.x, rect.y + pos, rect.w, band)
            shine = shine.clip(rect)
            if shine.w > 0 and shine.h > 0:
                glow = pygame.Surface((shine.w, shine.h), pygame.SRCALPHA)
                glow.fill((255, 255, 255, 62))
                surface.blit(glow, shine.topleft)

        # Texte de la publicité.
        if horizontal:
            size = max(6, int(rect.h * 0.58))
            image = self._ad_text(name, size, fg)
            if rect.h < 8 or rect.w < 18:
                return
            if image.get_width() <= rect.w - 4:
                surface.blit(image, image.get_rect(center=rect.center))
        else:
            size = max(6, int(rect.w * 0.58))
            image = self._ad_text(name, size, fg)
            rotated = pygame.transform.rotate(image, -90)
            if rect.w < 8 or rect.h < 18:
                return
            if rotated.get_height() <= rect.h - 4 and rotated.get_width() <= rect.w - 4:
                surface.blit(rotated, rotated.get_rect(center=rect.center))

    def _draw_ad_row(
        self,
        surface: pygame.Surface,
        x: float,
        y: float,
        length: float,
        thickness: float,
        now: float,
        horizontal: bool,
    ) -> None:
        panel = max(1, int(round(length / (thickness * 5.0))))
        step = length / panel
        for index in range(panel):
            if horizontal:
                rect = self._world_rect(
                    x + index * step,
                    y,
                    step - thickness * 0.06,
                    thickness,
                )
            else:
                rect = self._world_rect(
                    x,
                    y + index * step,
                    thickness,
                    step - thickness * 0.06,
                )
            if (
                rect.right < 0
                or rect.left > theme.WIDTH
                or rect.bottom < HUD_HEIGHT
                or rect.top > theme.HEIGHT
            ):
                continue
            self._draw_ad_panel(surface, rect, index, now, horizontal)

    def _draw_ad_boards(self, surface: pygame.Surface, cfg) -> None:
        """Panneaux LED animés sur les quatre bords du terrain."""
        apron = self.apron_y
        thickness = max(5.0, apron * 0.18)
        gap = apron * 0.02
        now = pygame.time.get_ticks() / 1000.0
        span_x = cfg.width
        span_y = cfg.height
        start_x = 0.0
        start_y = 0.0

        self._draw_ad_row(
            surface, start_x, cfg.height + gap, span_x, thickness, now, True
        )
        self._draw_ad_row(
            surface, start_x, -gap - thickness, span_x, thickness, now, True
        )
        left_x = -cfg.goal_depth - gap - thickness
        right_x = cfg.width + cfg.goal_depth + gap
        self._draw_ad_row(
            surface, left_x, start_y, span_y, thickness, now, False
        )
        self._draw_ad_row(
            surface, right_x, start_y, span_y, thickness, now, False
        )

    def _draw_dugouts(self, surface: pygame.Surface, cfg) -> None:
        apron = self.apron_y
        bench_h = apron * 0.55
        bench_w = bench_h * 2.5
        top_y = cfg.height + apron * 0.34
        entries = (
            (cfg.width * 0.235, "Red", self.session.home_team, -1),
            (cfg.width * 0.765, "Blue", self.session.away_team, 1),
        )
        for cx, team_key, team_data, side in entries:
            rect = self._world_rect(cx - bench_w / 2.0, top_y, bench_w, bench_h)
            accent = self._team_color(team_data, "primary", (240, 160, 32))

            shadow = pygame.Surface(
                (rect.w, max(3, int(rect.h * 0.20))), pygame.SRCALPHA
            )
            pygame.draw.ellipse(shadow, (0, 0, 0, 90), shadow.get_rect())
            surface.blit(
                shadow, (rect.x, rect.bottom - shadow.get_height() // 2)
            )

            image = self.sprites.dugout(rect.w, rect.h)
            if image is not None:
                surface.blit(image, rect.topleft)
            else:  # repli vectoriel si l'asset manque
                pygame.draw.rect(surface, (44, 52, 64), rect, border_radius=3)
                pygame.draw.rect(surface, (140, 152, 166), rect, 2, border_radius=3)

            # Bandeau aux couleurs du club sur la fasce avant du toit.
            stripe = pygame.Rect(
                rect.x + int(rect.w * 0.04),
                rect.y + int(rect.h * 0.05),
                int(rect.w * 0.92),
                max(2, int(rect.h * 0.05)),
            )
            pygame.draw.rect(surface, accent, stripe)
            theme.text(
                surface,
                team_data.short_name,
                (rect.centerx, rect.y + int(rect.h * 0.11)),
                max(8, int(rect.h * 0.18)),
                (238, 244, 240),
                True,
                "midtop",
            )

            # L'entraîneur se tient derrière les panneaux, devant son banc.
            coach_x = cx - side * bench_w * 0.30
            coach_y = cfg.height + apron * 0.28
            self._draw_coach(
                surface, (coach_x, coach_y), team_key, accent
            )

    def _shadow(self, width: int, height: int) -> pygame.Surface:
        key = (width, height)
        cached = self._shadow_cache.get(key)
        if cached is None:
            cached = pygame.Surface((width, height), pygame.SRCALPHA)
            pygame.draw.ellipse(cached, (0, 0, 0, 68), cached.get_rect())
            self._shadow_cache[key] = cached
        return cached

    def _player_size(self) -> int:
        return max(11, int(34 * self.scale))

    def _player_anim(self, player, facing: str, speed: float, celebration_pose: str | None) -> tuple[str, str, int, int]:
        tick = self.model.match_tick
        if celebration_pose is not None:
            if celebration_pose == "celebrate":
                return "celebrate", facing, (tick // 5) % 4, 0
            if celebration_pose == "idle":
                return "idle", facing, (tick // 26 + player.unique_id) % 2, 0
            return "run", facing, (tick // max(3, int(11 / max(speed, 0.6)))) % 4, 0
        if player.role == "GK":
            state = player.gk_state
            dive_dir = getattr(player, "gk_dive_dir", 0)
            direction = "down" if dive_dir > 0 else "up" if dive_dir < 0 else "right"
            angle = -90 if direction in ("up", "down") else 0
            if state == "DIVE":
                return "dive", direction, max(0, min(2, (12 - player.gk_anim_ticks) // 4)), angle
            if state == "GET_UP":
                return "dive", direction, 2, angle
            if state == "HOLD":
                return "catch", facing, (tick // 8) % 2, 0
        if getattr(player, "duel_state", "NONE") in ("STUMBLE", "FALL"):
            return "tackle", facing, 2 if player.duel_state == "FALL" else 1, 0
        elapsed = tick - getattr(player, "last_action_tick", -999)
        action = player.last_action_name or ""
        if 0 <= elapsed <= 7 and player.role != "GK" and action in ("PASS", "SHOT"):
            return "kick", facing, min(2, elapsed // 2), 0
        if speed > 0.25:
            interval = max(3, int(11 / max(speed, 0.6)))
            return "run", facing, (tick // interval + player.unique_id) % 4, 0
        return "idle", facing, (tick // 26 + player.unique_id) % 2, 0

    def _draw_player(self, surface: pygame.Surface, player, positions) -> None:
        pos = positions[player.unique_id] if positions else player.pos
        x, y = self._p(pos)
        size = self._player_size()
        speed = math.hypot(player.velocity[0], player.velocity[1])
        default_facing = (
            "right" if self.model.cfg.attack_sign.get(player.team, 1) > 0 else "left"
        )
        facing = self.facing.get(player.unique_id, default_facing)
        if speed > 0.15:
            facing = direction_from_velocity(player.velocity[0], player.velocity[1], facing)
            self.facing[player.unique_id] = facing
        celebration_pose = self.session.display_pose(player)
        pose, direction, index, angle = self._player_anim(player, facing, speed, celebration_pose)
        kind = "keeper" if player.role == "GK" else "player"
        image = self.sprites.player_frame(kind, player.team, pose, direction, index, size, angle)
        shadow_w, shadow_h = max(6, int(size * 0.62)), max(3, int(size * 0.20))
        surface.blit(self._shadow(shadow_w, shadow_h), (x - shadow_w // 2, y + int(size * 0.08)))
        if image is None:
            color = (235, 70, 70) if player.team == "Red" else (70, 120, 235)
            pygame.draw.circle(surface, color, (x, y), max(3, self._r(player.radius)))
            return
        surface.blit(image, image.get_rect(midbottom=(x, y + int(size * 0.25))))

    def _draw_labels(self, surface: pygame.Surface, players, positions) -> None:
        if (
            not self.show_labels
            or self.scale < 0.68
            or self.session.state == STATE_CELEBRATION
        ):
            return
        ball = self.model.ball.pos
        placed: list[pygame.Rect] = []
        ordered = sorted(
            players,
            key=lambda player: (
                math.hypot(player.pos[0] - ball[0], player.pos[1] - ball[1]),
                player.pos[1],
            ),
        )
        font = theme.font(10, True)
        for player in ordered:
            pos = positions[player.unique_id] if positions else player.pos
            x, y = self._p(pos)
            if not (-80 <= x <= theme.WIDTH + 80 and HUD_HEIGHT - 30 <= y <= theme.HEIGHT + 30):
                continue
            label = (
                f"{player.number} {player.name.split()[-1]}"
                if player.number
                else player.name
            )
            image = font.render(label, True, (248, 248, 248))
            size = self._player_size()
            candidates = [
                (x, y - int(size * 0.72) - 14),
                (x, y - int(size * 0.72) - 27),
                (x, y + int(size * 0.45) + 2),
            ]
            chosen: pygame.Rect | None = None
            for cx, cy in candidates:
                rect = image.get_rect(midtop=(cx, cy))
                inflated = rect.inflate(6, 2)
                if inflated.collidelist(placed) == -1:
                    chosen = rect
                    break
            if chosen is None:
                continue
            background = chosen.inflate(6, 2)
            chip = pygame.Surface(background.size, pygame.SRCALPHA)
            chip.fill((8, 18, 24, 150))
            surface.blit(chip, background.topleft)
            surface.blit(image, chosen.topleft)
            placed.append(background)

    def _ball_display_pos(self, positions) -> tuple[float, float]:
        if self.session.celebration is not None:
            if getattr(self.model, "goal_pause", 0) > 0:
                return (self.model.ball.pos[0], self.model.ball.pos[1])
            return self.session.celebration.ball_start
        return (self.model.ball.pos[0], self.model.ball.pos[1])

    def _draw_ball(self, surface: pygame.Surface, pos: tuple[float, float]) -> None:
        bx, by = self._p(pos)
        size = max(5, int(16 * self.scale))
        shadow_w, shadow_h = max(4, size), max(2, int(size * 0.4))
        surface.blit(self._shadow(shadow_w, shadow_h), (bx - shadow_w // 2, by + int(size * 0.15)))
        speed = math.hypot(self.model.ball.velocity[0], self.model.ball.velocity[1])
        self.ball_travel += math.hypot(
            pos[0] - self.prev_ball[0], pos[1] - self.prev_ball[1]
        )
        self.prev_ball = pos
        step = max(6.0, 22.0 - speed * 4.0)
        image = self.sprites.ball_frame(int(self.ball_travel / step) % 4, size)
        if image is not None:
            surface.blit(image, image.get_rect(center=(bx, by)))
        else:
            pygame.draw.circle(surface, (255, 255, 255), (bx, by), max(2, self._r(self.model.cfg.ball_radius)))

    # --------------------------------------------------------------- HUD
    def _draw_hud(self, surface: pygame.Surface) -> None:
        session = self.session
        pygame.draw.rect(surface, (10, 20, 28), (0, 0, theme.WIDTH, HUD_HEIGHT))
        pygame.draw.line(surface, theme.BORDER, (0, HUD_HEIGHT - 1), (theme.WIDTH, HUD_HEIGHT - 1), 1)
        home, away = session.home_team, session.away_team
        # Left identity.
        theme.shield(surface, home, (36, 36), 42)
        theme.text(surface, home.short_name, (64, 18), 18, theme.TEXT, True)
        theme.text(surface, home.name, (64, 40), 13, theme.TEXT_DIM)
        # Right identity.
        theme.shield(surface, away, (theme.WIDTH - 36, 36), 42)
        theme.text(surface, away.short_name, (theme.WIDTH - 64, 18), 18, theme.TEXT, True, "topright")
        theme.text(surface, away.name, (theme.WIDTH - 64, 40), 13, theme.TEXT_DIM, False, "topright")
        # Scoreboard, anchored on the exact centre line.
        board = pygame.Rect(theme.WIDTH // 2 - 190, 8, 380, 80)
        theme.panel(surface, board, fill=(16, 30, 38), border=(70, 108, 124), radius=8)
        mid_x = layout.center_x(board)
        score = f"{session.score['Red']}  -  {session.score['Blue']}"
        theme.text(surface, score, (mid_x, board.y + 6), 30, theme.TEXT, True, "midtop")
        theme.text(surface, session.clock_text(), (mid_x, board.y + 41), 18, theme.ORANGE, True, "midtop")
        added = session.added_text()
        if added:
            theme.text(surface, added, (mid_x + 42, board.y + 44), 12, theme.ORANGE, True, "midtop")
        theme.text(surface, session.period_text(), (mid_x, board.y + 62), 10, theme.TEXT_DIM, False, "midtop")
        # Match state hints.
        theme.text(surface, "FRIENDLY", (12, 66), 11, theme.TEXT_MUTED, True)
        theme.text(
            surface,
            f"SPEED {session.settings.sim_speed:g}x   CAM {self.mode.upper()}   ZOOM {self.zoom:.2f}   NAMES {'ON' if self.show_labels else 'OFF'}",
            (theme.WIDTH - 12, 66),
            11,
            theme.TEXT_MUTED,
            False,
            "topright",
        )
        self._draw_event_feed(surface)
        self._draw_radar(surface)

    def _draw_event_feed(self, surface: pygame.Surface) -> None:
        goals = self.session.goal_log()[-3:]
        y = theme.HEIGHT - 22 - 20 * max(1, len(goals))
        if not goals:
            return
        for goal in goals:
            color = theme.RED if goal["team"] == "Red" else theme.BLUE
            text = f"{goal['minute']:>2}'  GOAL  {goal['scorer']}   {goal['score']}"
            theme.text(surface, text, (18, y), 13, color, True)
            y += 20

    def _draw_radar(self, surface: pygame.Surface) -> None:
        cfg = self.model.cfg
        rect = pygame.Rect(theme.WIDTH - 208, theme.HEIGHT - 126, 188, 106)
        theme.panel(surface, rect, fill=(8, 18, 24), border=theme.BORDER, radius=6)
        inner = rect.inflate(-10, -10)
        pygame.draw.rect(surface, (26, 76, 40), inner, border_radius=3)
        pygame.draw.rect(surface, (150, 190, 160), inner, 1, border_radius=3)
        pygame.draw.line(surface, (150, 190, 160), (inner.centerx, inner.top), (inner.centerx, inner.bottom), 1)
        positions = self.session.display_positions()
        for player in self.model.players:
            pos = positions[player.unique_id] if positions else player.pos
            px = inner.left + int(pos[0] / cfg.width * inner.width)
            py = inner.top + int(pos[1] / cfg.height * inner.height)
            color = theme.RED if player.team == "Red" else theme.BLUE
            pygame.draw.circle(surface, color, (px, py), 2)
        ball = self._ball_display_pos(positions)
        bx = inner.left + int(ball[0] / cfg.width * inner.width)
        by = inner.top + int(ball[1] / cfg.height * inner.height)
        pygame.draw.circle(surface, theme.WHITE, (bx, by), 2)

    def _draw_kickoff(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface((theme.WIDTH, theme.HEIGHT), pygame.SRCALPHA)
        overlay.fill((4, 10, 14, 120))
        surface.blit(overlay, (0, 0))
        center = (theme.WIDTH // 2, theme.HEIGHT // 2 + 20)
        theme.text(surface, "KICK OFF", center, 54, theme.TEXT, True, "center")
        theme.text(
            surface,
            "Press SPACE or click to start",
            (center[0], center[1] + 54),
            20,
            theme.ORANGE,
            True,
            "center",
        )
        theme.text(
            surface,
            "The whistle is yours.",
            (center[0], center[1] + 84),
            14,
            theme.TEXT_DIM,
            False,
            "center",
        )

    def _draw_goal_banner(self, surface: pygame.Surface) -> None:
        info = self.session.celebration_info()
        if info is None or self.session.celebration is None:
            return
        if not self.session.celebration.banner_visible():
            return
        color = theme.RED if info["team"] == "Red" else theme.BLUE
        y = 150
        theme.text(surface, "GOAL!", (theme.WIDTH // 2, y), 72, theme.ORANGE, True, "center")
        theme.text(
            surface,
            f"{info['scorer']}  {info['minute']}'",
            (theme.WIDTH // 2, y + 76),
            28,
            theme.TEXT,
            True,
            "center",
        )
        theme.text(
            surface,
            info["team_name"].upper(),
            (theme.WIDTH // 2, y + 110),
            16,
            color,
            True,
            "center",
        )
        theme.text(
            surface,
            "SPACE / CLICK TO CONTINUE",
            (theme.WIDTH // 2, theme.HEIGHT - 42),
            13,
            theme.TEXT_DIM,
            True,
            "center",
        )


__all__ = ["HUD_HEIGHT", "MatchRenderer"]
