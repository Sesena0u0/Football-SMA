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


class MatchRenderer:
    def __init__(self, session: MatchSession) -> None:
        self.session = session
        self.model = session.model
        self.view_w = theme.WIDTH
        self.view_h = theme.HEIGHT - HUD_HEIGHT
        self.goal_margin = max(
            12.0,
            self.model.cfg.goal_depth + 8.0,
            self.model.cfg.width * 0.015,
            self.model.cfg.height * 0.015,
        )
        self.full_scale = min(
            self.view_w / (self.model.cfg.width + 2 * self.goal_margin),
            self.view_h / (self.model.cfg.height + 2 * self.goal_margin),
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

    def _clamp_camera(self, value: float, world_size: float, view_size: float) -> float:
        low = -self.goal_margin
        high = world_size - view_size + self.goal_margin
        if high <= low:
            return (world_size - view_size) / 2.0
        return max(low, min(high, value))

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
        target_x = self._clamp_camera(target_x, cfg.width, world_w)
        target_y = self._clamp_camera(target_y, cfg.height, world_h)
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
        players = list(self.model.players)
        positions = self.session.display_positions()
        ball_pos = self._ball_display_pos(positions)
        entities: list[tuple[float, int, object]] = []
        for player in players:
            pos = positions[player.unique_id] if positions else player.pos
            entities.append((pos[1] + player.radius * 0.4, 1, player))
        entities.append((ball_pos[1] + 6.0, 0, "ball"))
        entities.sort(key=lambda item: (item[0], item[1]))
        for _, _, entity in entities:
            if entity == "ball":
                self._draw_ball(surface, ball_pos)
            else:
                self._draw_player(surface, entity, positions)
        self._draw_hud(surface)
        if self.session.state == STATE_PRE_KICKOFF:
            self._draw_kickoff(surface)
        if self.session.state == STATE_CELEBRATION:
            self._draw_goal_banner(surface)

    def _draw_pitch(self, surface: pygame.Surface, cfg) -> None:
        field = self._world_rect(0, 0, cfg.width, cfg.height)
        pygame.draw.rect(surface, (34, 139, 34), field)
        # Subtle mowing bands, keeping the current hand-drawn pitch identity.
        band_width = cfg.width / 10.0
        for index in range(1, 10, 2):
            rect = self._world_rect(index * band_width, 0, band_width, cfg.height)
            pygame.draw.rect(surface, (42, 148, 40), rect)
        white = (238, 246, 240)
        line_w = max(1, int(2 * self.scale))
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
        line_w = max(1, int(1.4 * self.scale))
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
        if self.show_labels and self.scale > 1.25 and self.session.state not in (STATE_CELEBRATION,):
            label = f"{player.number} {player.name.split()[-1]}" if player.number else player.name
            top = y - int(size * 0.65) - 16
            theme.text(surface, label, (x, top), 12, (20, 20, 20), True, "center")
            theme.text(surface, label, (x, top - 1), 12, (245, 245, 245), True, "center")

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
            f"SPEED {session.settings.sim_speed:g}x   CAM {self.mode.upper()}   ZOOM {self.zoom:.2f}",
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
