"""Pygame rendering - external observer of the model.

Two cameras:

- ``follow``: smooth camera that follows the ball (like a football game);
- ``full``: entire pitch fitted to the screen.

``C`` switches between the two, ``+``/``-`` adjust the zoom of the following camera.
No game logic here.
"""

from __future__ import annotations

import math

import pygame

from .config import MODE_LABELS
from .resources import resource_path
from .sprites import SpriteBank, direction_from_velocity


class Viewer:
    def __init__(self, model) -> None:
        pygame.init()
        self.model = model
        cfg = model.cfg
        self.hud_height = 96

        info = pygame.display.Info()
        screen_w = info.current_w if info.current_w > 0 else 1280
        screen_h = info.current_h if info.current_h > 0 else 800
        max_w = max(800, min(1200, screen_w - 80))
        max_h = max(500, min(760, screen_h - 200))

        self.goal_margin = max(
            12.0, cfg.goal_depth + 8.0, cfg.width * 0.015, cfg.height * 0.015
        )
        # Inner window at the edges of the screen, with the correct aspect ratio and a margin
        # to see the goals even in the 'full pitch' view.
        fit = min(
            max_w / (cfg.width + 2.0 * self.goal_margin),
            max_h / (cfg.height + 2.0 * self.goal_margin),
        )
        self.view_w = max(400, int(cfg.width * fit))
        self.view_h = max(300, int(cfg.height * fit))
        self.full_scale = min(
            self.view_w / (cfg.width + 2.0 * self.goal_margin),
            self.view_h / (cfg.height + 2.0 * self.goal_margin),
        )

        self.screen = pygame.display.set_mode(
            (self.view_w, self.view_h + self.hud_height)
        )
        pygame.display.set_caption(
            f"Football SMA - {MODE_LABELS.get(cfg.mode, cfg.mode)}"
        )
        try:
            pygame.display.set_icon(
                pygame.image.load(str(resource_path("assets", "icon.png")))
            )
        except Exception:
            pass
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("consolas", 17)
        self.small = pygame.font.SysFont("consolas", 13)

        self.paused = False
        self.show_info = True
        self.step_requested = False
        self.reset_requested = False
        self.running = True

        self.view_mode = "follow"  # follow | full
        self.zoom = 1.0
        self.scale = self.full_scale
        self.cam_x = 0.0
        self.cam_y = 0.0
        self._camera_ready = False

        # Pixel art design: players, goalkeeper and ball only.
        # The pitch is still drawn by hand further down in 'draw'.
        self.sprites = SpriteBank()
        self.facing: dict[int, str] = {}
        self._shadow_cache: dict[tuple[int, int], pygame.Surface] = {}
        self._prev_ball_pos = model.ball.pos
        self.ball_travel = 0.0

    # ------------------------------------------------------------- events
    def handle_events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    self.running = False
                elif event.key == pygame.K_SPACE:
                    self.paused = not self.paused
                elif event.key in (pygame.K_n, pygame.K_RIGHT):
                    self.step_requested = True
                elif event.key == pygame.K_r:
                    self.reset_requested = True
                elif event.key == pygame.K_i:
                    self.show_info = not self.show_info
                elif event.key == pygame.K_c:
                    self.view_mode = "full" if self.view_mode == "follow" else "follow"
                    self._camera_ready = False
                elif event.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                    self.zoom = min(2.2, self.zoom * 1.12)
                elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    self.zoom = max(0.55, self.zoom / 1.12)
        return self.running

    # Webcam
    def _clamp_camera(self, value: float, world_size: float, view_size: float) -> float:
        margin = self.goal_margin
        low = -margin
        high = world_size - view_size + margin
        if high <= low:
            return (world_size - view_size) / 2.0
        return max(low, min(high, value))

    def _update_camera(self) -> None:
        cfg = self.model.cfg
        ball = self.model.ball
        if self.view_mode == "full":
            self.scale = self.full_scale
            world_w = self.view_w / self.scale
            world_h = self.view_h / self.scale
            target_x = (cfg.width - world_w) / 2.0
            target_y = (cfg.height - world_h) / 2.0
        else:
            # We zoom in a little more than the full pitch.
            self.scale = self.full_scale * 1.45 * self.zoom
            world_w = self.view_w / self.scale
            world_h = self.view_h / self.scale
            # Slightly looking towards the front of the ball.
            look_x = ball.velocity[0] * 7.0
            look_y = ball.velocity[1] * 7.0
            target_x = ball.pos[0] + look_x - world_w / 2.0
            target_y = ball.pos[1] + look_y - world_h / 2.0

        target_x = self._clamp_camera(target_x, cfg.width, world_w)
        target_y = self._clamp_camera(target_y, cfg.height, world_h)

        if not self._camera_ready:
            self.cam_x, self.cam_y = target_x, target_y
            self._camera_ready = True
        else:
            # Smooth Lerp: The camera moves to its target without jumping.
            self.cam_x += (target_x - self.cam_x) * 0.10
            self.cam_y += (target_y - self.cam_y) * 0.10

    # -------------------------------------------------------------- draw
    def _p(self, pos: tuple[float, float]) -> tuple[int, int]:
        return (
            int((pos[0] - self.cam_x) * self.scale),
            int((pos[1] - self.cam_y) * self.scale) + self.hud_height,
        )

    def _r(self, value: float) -> int:
        return max(1, int(value * self.scale))

    def _world_rect(
        self, x: float, y: float, w: float, h: float
    ) -> pygame.Rect:
        return pygame.Rect(
            int((x - self.cam_x) * self.scale),
            int((y - self.cam_y) * self.scale) + self.hud_height,
            max(1, int(w * self.scale)),
            max(1, int(h * self.scale)),
        )

    # --------------------------------------------------------------- filets
    def _net_deform(
        self, x: float, y: float, side: int
    ) -> tuple[float, float]:
        """Deforms the net around the ball (visual physics of the net)."""
        model = self.model
        impulse = getattr(model, "net_impulse", 0.0)
        goal_side = getattr(model, "goal_side", None)
        if impulse <= 0.001 or goal_side is None:
            return x, y
        active = (
            side > 0 and self.model.cfg.opponent_goal_x(goal_side) >= self.model.cfg.width
        ) or (
            side < 0 and self.model.cfg.opponent_goal_x(goal_side) <= 0.0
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

    def _net_point(
        self, x: float, y: float, side: int
    ) -> tuple[int, int]:
        wx, wy = self._net_deform(x, y, side)
        return self._p((wx, wy))

    def _draw_goal(self, cfg, side: int) -> None:
        """Draw a goal with a mesh net that deforms."""
        depth = cfg.goal_depth
        top, bottom = cfg.goal_top, cfg.goal_bottom
        front_x = 0.0 if side < 0 else cfg.width
        back_x = -depth if side < 0 else cfg.width + depth
        net_color = (205, 218, 212)
        frame_color = (248, 248, 248)
        line_w = max(1, int(1.4 * self.scale))

        # Meshes: depth lines then width lines.
        steps_depth = 7
        steps_width = 12
        for i in range(steps_depth + 1):
            u = i / steps_depth
            x = front_x + side * depth * u
            pygame.draw.line(
                self.screen,
                net_color,
                self._net_point(x, top, side),
                self._net_point(x, bottom, side),
                1,
            )
        for j in range(steps_width + 1):
            v = j / steps_width
            y = top + (bottom - top) * v
            pygame.draw.line(
                self.screen,
                net_color,
                self._net_point(front_x, y, side),
                self._net_point(back_x, y, side),
                1,
            )

        # Frame: posts, bar and back.
        pygame.draw.line(
            self.screen,
            frame_color,
            self._p((front_x, top)),
            self._p((front_x, bottom)),
            line_w + 1,
        )
        pygame.draw.line(
            self.screen,
            frame_color,
            self._net_point(back_x, top, side),
            self._net_point(back_x, bottom, side),
            line_w,
        )
        pygame.draw.line(
            self.screen,
            frame_color,
            self._p((front_x, top)),
            self._net_point(back_x, top, side),
            line_w,
        )
        pygame.draw.line(
            self.screen,
            frame_color,
            self._p((front_x, bottom)),
            self._net_point(back_x, bottom, side),
            line_w,
        )

    def draw(self) -> None:
        self._update_camera()
        model = self.model
        cfg = model.cfg
        self.screen.fill((16, 24, 20))

        # Ground.
        field_rect = self._world_rect(0.0, 0.0, cfg.width, cfg.height)
        pygame.draw.rect(self.screen, (34, 139, 34), field_rect)

        white = (245, 245, 245)
        line_w = max(1, int(2 * self.scale))
        center_x, center_y = cfg.width / 2.0, cfg.height / 2.0
        pygame.draw.line(
            self.screen,
            white,
            self._p((center_x, 0.0)),
            self._p((center_x, cfg.height)),
            line_w,
        )
        circle_radius = min(cfg.width, cfg.height) * 0.09
        pygame.draw.circle(
            self.screen,
            white,
            self._p((center_x, center_y)),
            max(4, int(circle_radius * self.scale)),
            line_w,
        )
        pygame.draw.circle(
            self.screen, white, self._p((center_x, center_y)), max(2, self._r(4.0))
        )

        # Goals: Dynamic net (the ball is held in it and deforms the mesh).
        self._draw_goal(cfg, -1)
        self._draw_goal(cfg, 1)

        # Repair areas (proportional to the land).
        box_w = cfg.width * 0.17
        box_h = cfg.height * 0.44
        pygame.draw.rect(
            self.screen,
            white,
            self._world_rect(0.0, center_y - box_h / 2.0, box_w, box_h),
            line_w,
        )
        pygame.draw.rect(
            self.screen,
            white,
            self._world_rect(
                cfg.width - box_w, center_y - box_h / 2.0, box_w, box_h
            ),
            line_w,
        )

        # Players and ball sorted by depth. We use the line of the feet
        # actually drawn, not the centre of the circle: 16x16 sprites have
        # a transparent margin at the bottom. The balloon is compared by its bottom
        # sprite, otherwise it artificially remains behind the legs.
        entities: list[tuple[float, int, object | None]] = [
            (player.pos[1] + player.radius * 0.4, 1, player)
            for player in model.players
        ]
        entities.append((model.ball.pos[1] + 6.0, 0, None))
        entities.sort(key=lambda item: (item[0], item[1]))

        for _, _, player in entities:
            if player is None:
                self._draw_ball()
            else:
                self._draw_player(player)

        self._draw_hud()

    # ------------------------------------------------------------ sprites
    def _goal_team(self) -> str | None:
        """Team that has just scored (for the celebration animation)."""
        events = self.model.goal_events
        if not events:
            return None
        event = events[-1]
        age = self.model.match_tick - int(event["tick"])
        if 0 <= age <= 55:
            return str(event["team"])
        return None

    def _player_size(self) -> int:
        return max(11, int(34 * self.scale))

    def _shadow(self, width: int, height: int) -> pygame.Surface:
        key = (width, height)
        cached = self._shadow_cache.get(key)
        if cached is None:
            cached = pygame.Surface((width, height), pygame.SRCALPHA)
            pygame.draw.ellipse(cached, (0, 0, 0, 70), cached.get_rect())
            self._shadow_cache[key] = cached
        return cached

    def _player_anim(
        self,
        player,
        facing: str,
        speed: float,
        celebrate: bool,
    ) -> tuple[str, str, int, int]:
        """Flip (pose, direction, frame index, rotation)."""
        tick = self.model.match_tick

        if celebrate:
            return "celebrate", facing, (tick // 5) % 4, 0

        if player.role == "GK":
            state = player.gk_state
            dive_dir = getattr(player, "gk_dive_dir", 0)
            direction = (
                "down" if dive_dir > 0 else "up" if dive_dir < 0 else "right"
            )
            angle = -90 if direction in ("up", "down") else 0
            if state == "DIVE":
                progress = max(0, min(2, (12 - player.gk_anim_ticks) // 4))
                return "dive", direction, progress, angle
            if state == "GET_UP":
                return "dive", direction, 2, angle
            if state == "HOLD":
                return "catch", facing, (tick // 8) % 2, 0

        if getattr(player, "duel_state", "NONE") in ("STUMBLE", "FALL"):
            index = 2 if player.duel_state == "FALL" else 1
            return "tackle", facing, index, 0

        elapsed = tick - getattr(player, "last_action_tick", -999)
        action = player.last_action_name or ""
        if 0 <= elapsed <= 7 and player.role != "GK":
            if action in ("PASS", "SHOT"):
                return "kick", facing, min(2, elapsed // 2), 0

        if speed > 0.25:
            interval = max(3, int(11 / max(speed, 0.6)))
            return "run", facing, (tick // interval + player.unique_id) % 4, 0
        return "idle", facing, (tick // 26 + player.unique_id) % 2, 0

    def _draw_player(self, player) -> None:
        x, y = self._p(player.pos)
        size = self._player_size()
        speed = math.hypot(player.velocity[0], player.velocity[1])
        default_facing = "right" if player.team == "Red" else "left"
        facing = self.facing.get(player.unique_id, default_facing)
        if speed > 0.15:
            facing = direction_from_velocity(
                player.velocity[0], player.velocity[1], facing
            )
            self.facing[player.unique_id] = facing

        celebrate = self._goal_team() == player.team
        kind = "keeper" if player.role == "GK" else "player"
        pose, direction, index, angle = self._player_anim(
            player, facing, speed, celebrate
        )
        image = self.sprites.player_frame(
            kind, player.team, pose, direction, index, size, angle
        )

        # Shadow common to the sprite and the vector fold.
        self.screen.blit(
            self._shadow(max(6, int(size * 0.62)), max(3, int(size * 0.20))),
            (x - max(6, int(size * 0.62)) // 2, y + int(size * 0.08)),
        )

        if image is None:
            self._draw_player_fallback(player, x, y)
        else:
            rect = image.get_rect(midbottom=(x, y + int(size * 0.25)))
            self.screen.blit(image, rect)

        if self.show_info and self.scale > 0.7:
            suffix = ""
            if player.role == "GK":
                suffix = f" {player.gk_state}"
                if player.gk_save_type:
                    suffix += f"/{player.gk_save_type}"
            label = f"{player.role}{player.slot}{suffix}"
            top = y - int(size * 0.65) - 16
            shadow = self.small.render(label, True, (20, 20, 20))
            self.screen.blit(shadow, (x - 12 + 1, top + 1))
            self.screen.blit(self.small.render(label, True, (255, 255, 255)), (x - 12, top))

    def _draw_player_fallback(self, player, x: int, y: int) -> None:
        """Legacy vector rendering, retained if the pack is missing."""
        radius = max(3, self._r(player.radius))
        if player.team == "Red":
            color = (235, 70, 70)
        else:
            color = (70, 120, 235)
        if player.role == "GK":
            color = (240, 200, 60) if player.team == "Red" else (90, 190, 230)
            gk_w = max(10, int(18 * self.scale))
            gk_h = max(22, int(44 * self.scale))
            rect = pygame.Rect(x - gk_w // 2, y - gk_h // 2, gk_w, gk_h)
            pygame.draw.rect(
                self.screen, color, rect, border_radius=max(3, gk_w // 2)
            )
            pygame.draw.rect(
                self.screen,
                (20, 20, 20),
                rect,
                2,
                border_radius=max(3, gk_w // 2),
            )
        else:
            pygame.draw.circle(self.screen, color, (x, y), radius)
            pygame.draw.circle(self.screen, (20, 20, 20), (x, y), radius, 2)

    def _draw_ball(self) -> None:
        ball = self.model.ball
        dx = ball.pos[0] - self._prev_ball_pos[0]
        dy = ball.pos[1] - self._prev_ball_pos[1]
        self.ball_travel += math.hypot(dx, dy)
        self._prev_ball_pos = ball.pos

        bx, by = self._p(ball.pos)
        size = max(5, int(16 * self.scale))
        self.screen.blit(
            self._shadow(max(4, size), max(2, int(size * 0.4))),
            (bx - max(4, size) // 2, by + int(size * 0.15)),
        )

        speed = math.hypot(ball.velocity[0], ball.velocity[1])
        step = max(6.0, 22.0 - speed * 4.0)
        frame = int(self.ball_travel / step) % 4
        image = self.sprites.ball_frame(frame, size)
        if image is not None:
            self.screen.blit(image, image.get_rect(center=(bx, by)))
            return

        ball_r = max(2, self._r(self.model.cfg.ball_radius))
        pygame.draw.circle(self.screen, (255, 255, 255), (bx, by), ball_r)
        pygame.draw.circle(self.screen, (10, 10, 10), (bx, by), ball_r, 1)

    def _draw_hud(self) -> None:
        model = self.model
        cfg = model.cfg
        # Opaque bar: prevents a sprite near the top edge of the field
        # overlaps into the HUD. The pitch itself is not modified.
        pygame.draw.rect(
            self.screen, (16, 24, 20), pygame.Rect(0, 0, self.view_w, self.hud_height)
        )
        score = f"{model.score['Red']} - {model.score['Blue']}"
        title = self.font.render(
            f"{MODE_LABELS.get(cfg.mode, cfg.mode)}   score {score}", True, (255, 255, 255)
        )
        self.screen.blit(title, (12, 8))

        status = "PAUSE" if self.paused else f"tick {model.match_tick}/{cfg.max_ticks}"
        self.screen.blit(self.font.render(status, True, (220, 220, 120)), (12, 32))

        owner = model.ball.owner
        possession = (
            f"ball: {owner.team} {owner.role}"
            if owner is not None
            else "loose ball"
        )
        self.screen.blit(self.font.render(possession, True, (200, 220, 200)), (250, 32))

        cam = f"CAM {self.view_mode}  zoom {self.zoom:.2f}"
        self.screen.blit(self.small.render(cam, True, (180, 220, 255)), (12, 54))
        help_text = "C camera | +/- zoom | SPACE pause | N step | R reset | I info"
        self.screen.blit(self.small.render(help_text, True, (180, 180, 180)), (250, 54))

        if self.show_info and owner is not None:
            line = (
                f"{owner.team} {owner.role} | {owner.state} | I={owner.intention} | "
                f"plan={owner.current_plan} | "
                f"{owner.last_action.name if owner.last_action else '-'}"
            )
            self.screen.blit(
                self.small.render(line[:140], True, (255, 240, 180)), (12, 76)
            )

        pygame.display.flip()

    def tick(self, fps: int) -> None:
        self.clock.tick(fps)

    def close(self) -> None:
        pygame.quit()
