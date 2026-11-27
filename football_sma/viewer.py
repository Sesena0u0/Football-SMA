"""Rendu pygame — observateur externe du modèle.

Deux caméras :

- ``follow`` : caméra fluide qui suit le ballon (comme un jeu de foot) ;
- ``full`` : terrain entier adapté à l'écran.

``C`` bascule entre les deux, ``+``/``-`` règlent le zoom de la caméra qui suit.
Aucune logique de jeu ici.
"""

from __future__ import annotations

from pathlib import Path

import pygame

from .config import MODE_LABELS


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

        self.goal_margin = max(12.0, cfg.width * 0.015, cfg.height * 0.015)
        # Fenêtre intérieure aux bords de l'écran, au bon ratio, avec une marge
        # pour voir les buts même en vue « terrain complet ».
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
            f"Football multi-agent — {MODE_LABELS.get(cfg.mode, cfg.mode)}"
        )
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

        self.gk_dive_sprite = None
        sprite_path = Path("assets/gk_dive.png")
        if sprite_path.exists():
            try:
                self.gk_dive_sprite = pygame.image.load(
                    str(sprite_path)
                ).convert_alpha()
            except pygame.error:
                self.gk_dive_sprite = None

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

    # ------------------------------------------------------------- caméra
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
            # On zoome un peu plus que le terrain complet.
            self.scale = self.full_scale * 1.45 * self.zoom
            world_w = self.view_w / self.scale
            world_h = self.view_h / self.scale
            # Léger regard vers l'avant du ballon.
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
            # Lerp fluide : la caméra rejoint sa cible sans sauter.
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

    def draw(self) -> None:
        self._update_camera()
        model = self.model
        cfg = model.cfg
        self.screen.fill((16, 24, 20))

        # Terrain.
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

        # Buts.
        goal_depth = max(8.0, cfg.width * 0.012)
        left_goal = self._world_rect(
            -goal_depth, cfg.goal_top, goal_depth, cfg.goal_width
        )
        right_goal = self._world_rect(
            cfg.width, cfg.goal_top, goal_depth, cfg.goal_width
        )
        pygame.draw.rect(self.screen, (235, 235, 235), left_goal)
        pygame.draw.rect(self.screen, (235, 235, 235), right_goal)

        # Surfaces de réparation (proportionnelles au terrain).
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

        # Joueurs.
        for player in model.players:
            x, y = self._p(player.pos)
            radius = max(3, self._r(player.radius))
            if player.team == "Red":
                color = (235, 70, 70)
            else:
                color = (70, 120, 235)
            if player.role == "GK":
                color = (240, 200, 60) if player.team == "Red" else (90, 190, 230)
                gk_w = max(10, int(18 * self.scale))
                gk_h = max(22, int(44 * self.scale))
                if player.gk_state == "GET_UP":
                    # Le gardien est au sol : on garde la silhouette latérale
                    # rectangulaire (pas d'ellipse horizontale/ovale).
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
                elif player.gk_state == "DIVE" or player.gk_anim_ticks > 0:
                    dive_dir = getattr(player, "gk_dive_dir", 0)
                    if self.gk_dive_sprite is not None:
                        image = pygame.transform.smoothscale(
                            self.gk_dive_sprite, (gk_w, gk_h)
                        )
                        image = pygame.transform.flip(image, dive_dir < 0, False)
                        self.screen.blit(image, image.get_rect(center=(x, y)))
                    else:
                        if dive_dir > 0:
                            rect = pygame.Rect(x - gk_w // 2, y - 6, gk_w, gk_h)
                        elif dive_dir < 0:
                            rect = pygame.Rect(
                                x - gk_w // 2, y - gk_h + 6, gk_w, gk_h
                            )
                        else:
                            rect = pygame.Rect(
                                x - gk_w // 2, y - gk_h // 2, gk_w, gk_h
                            )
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
            else:
                pygame.draw.circle(self.screen, color, (x, y), radius)
                pygame.draw.circle(self.screen, (20, 20, 20), (x, y), radius, 2)

            if self.show_info and self.scale > 0.5:
                suffix = ""
                if player.role == "GK":
                    suffix = f" {player.gk_state}"
                    if player.gk_save_type:
                        suffix += f"/{player.gk_save_type}"
                label = self.small.render(
                    f"{player.role}{player.slot}{suffix}", True, (255, 255, 255)
                )
                self.screen.blit(label, (x - 12, y - radius - 14))

        bx, by = self._p(model.ball.pos)
        ball_r = max(2, self._r(cfg.ball_radius))
        pygame.draw.circle(self.screen, (255, 255, 255), (bx, by), ball_r)
        pygame.draw.circle(self.screen, (10, 10, 10), (bx, by), ball_r, 1)

        self._draw_hud()

    def _draw_hud(self) -> None:
        model = self.model
        cfg = model.cfg
        score = f"{model.score['Red']} - {model.score['Blue']}"
        title = self.font.render(
            f"{MODE_LABELS.get(cfg.mode, cfg.mode)}   score {score}", True, (255, 255, 255)
        )
        self.screen.blit(title, (12, 8))

        status = "PAUSE" if self.paused else f"tick {model.match_tick}/{cfg.max_ticks}"
        self.screen.blit(self.font.render(status, True, (220, 220, 120)), (12, 32))

        owner = model.ball.owner
        possession = (
            f"ballon: {owner.team} {owner.role}"
            if owner is not None
            else "ballon libre"
        )
        self.screen.blit(self.font.render(possession, True, (200, 220, 200)), (250, 32))

        cam = f"CAM {self.view_mode}  zoom {self.zoom:.2f}"
        self.screen.blit(self.small.render(cam, True, (180, 220, 255)), (12, 54))
        help_text = "C caméra · +/- zoom · ESPACE pause · N pas · R reset · I infos"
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
