"""Rendu pygame — observateur externe du modèle.

Aucune logique de jeu ici : uniquement de l'affichage et des contrôles. Le modèle
peut donc tourner en headless pour les expériences.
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
        self.hud_height = 74
        self.width = int(cfg.width)
        self.height = int(cfg.height)
        self.screen = pygame.display.set_mode((self.width, self.height + self.hud_height))
        pygame.display.set_caption(f"Football multi-agent — {MODE_LABELS.get(cfg.mode, cfg.mode)}")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("consolas", 17)
        self.small = pygame.font.SysFont("consolas", 13)
        self.paused = False
        self.show_info = True
        self.step_requested = False
        self.reset_requested = False
        self.running = True
        self.gk_dive_sprite = None
        sprite_path = Path("assets/gk_dive.png")
        if sprite_path.exists():
            try:
                self.gk_dive_sprite = pygame.image.load(str(sprite_path)).convert_alpha()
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
        return self.running

    # -------------------------------------------------------------- draw
    def _p(self, pos: tuple[float, float]) -> tuple[int, int]:
        return (int(pos[0]), int(pos[1]) + self.hud_height)

    def draw(self) -> None:
        model = self.model
        cfg = model.cfg
        self.screen.fill((16, 24, 20))

        field_rect = pygame.Rect(0, self.hud_height, self.width, self.height)
        pygame.draw.rect(self.screen, (34, 139, 34), field_rect)

        white = (245, 245, 245)
        # Ligne médiane, rond central.
        pygame.draw.line(
            self.screen,
            white,
            (self.width // 2, self.hud_height),
            (self.width // 2, self.hud_height + self.height),
            2,
        )
        pygame.draw.circle(
            self.screen,
            white,
            (self.width // 2, self.hud_height + self.height // 2),
            70,
            2,
        )
        pygame.draw.circle(
            self.screen,
            white,
            (self.width // 2, self.hud_height + self.height // 2),
            4,
        )

        # Buts.
        goal_top = self.hud_height + int(cfg.goal_top)
        goal_bottom = self.hud_height + int(cfg.goal_bottom)
        pygame.draw.rect(self.screen, (230, 230, 230), (0, goal_top, 10, goal_bottom - goal_top))
        pygame.draw.rect(
            self.screen,
            (230, 230, 230),
            (self.width - 10, goal_top, 10, goal_bottom - goal_top),
        )

        # Surface de réparation simplifiée.
        pygame.draw.rect(
            self.screen, white, (0, self.hud_height + self.height // 2 - 150, 150, 300), 2
        )
        pygame.draw.rect(
            self.screen,
            white,
            (self.width - 150, self.hud_height + self.height // 2 - 150, 150, 300),
            2,
        )

        # Joueurs et ballon.
        for player in model.players:
            x, y = self._p(player.pos)
            if player.team == "Red":
                color = (235, 70, 70)
            else:
                color = (70, 120, 235)
            if player.role == "GK":
                color = (240, 200, 60) if player.team == "Red" else (90, 190, 230)
                if player.gk_state == "GET_UP":
                    # Le gardien est au sol : silhouette allongée latéralement,
                    # pas une ellipse étirée vers l'avant.
                    rect = pygame.Rect(x - 9, y - 22, 18, 44)
                    pygame.draw.ellipse(self.screen, color, rect)
                    pygame.draw.ellipse(self.screen, (20, 20, 20), rect, 2)
                elif player.gk_state == "DIVE" or player.gk_anim_ticks > 0:
                    dive_dir = getattr(player, "gk_dive_dir", 0)
                    if self.gk_dive_sprite is not None:
                        image = pygame.transform.smoothscale(self.gk_dive_sprite, (18, 44))
                        # Une seule image suffit : le flip gère le côté du plongeon.
                        image = pygame.transform.flip(image, dive_dir < 0, False)
                        rect = image.get_rect(center=(x, y))
                        self.screen.blit(image, rect)
                    else:
                        if dive_dir > 0:
                            rect = pygame.Rect(x - 9, y - 6, 18, 44)
                        elif dive_dir < 0:
                            rect = pygame.Rect(x - 9, y - 38, 18, 44)
                        else:
                            rect = pygame.Rect(x - 9, y - 22, 18, 44)
                        pygame.draw.rect(self.screen, color, rect, border_radius=9)
                        pygame.draw.rect(
                            self.screen, (20, 20, 20), rect, 2, border_radius=9
                        )
                else:
                    pygame.draw.circle(self.screen, color, (x, y), int(player.radius))
                    pygame.draw.circle(
                        self.screen, (20, 20, 20), (x, y), int(player.radius), 2
                    )
            else:
                pygame.draw.circle(self.screen, color, (x, y), int(player.radius))
                pygame.draw.circle(
                    self.screen, (20, 20, 20), (x, y), int(player.radius), 2
                )
            if self.show_info:
                suffix = ""
                if player.role == "GK":
                    suffix = f" {player.gk_state}"
                    if player.gk_save_type:
                        suffix += f"/{player.gk_save_type}"
                label = self.small.render(
                    f"{player.role}{player.slot}{suffix}", True, (255, 255, 255)
                )
                self.screen.blit(label, (x - 12, y - player.radius - 14))

        bx, by = self._p(model.ball.pos)
        pygame.draw.circle(self.screen, (255, 255, 255), (bx, by), int(cfg.ball_radius))
        pygame.draw.circle(self.screen, (10, 10, 10), (bx, by), int(cfg.ball_radius), 1)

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
        self.screen.blit(self.font.render(status, True, (220, 220, 120)), (12, 34))

        owner = model.ball.owner
        possession = f"ballon: {owner.team} {owner.role}" if owner is not None else "ballon libre"
        self.screen.blit(self.font.render(possession, True, (200, 220, 200)), (250, 34))

        if self.show_info and owner is not None:
            line = (
                f"{owner.team} {owner.role} | {owner.state} | I={owner.intention} | "
                f"plan={owner.current_plan} | {owner.last_action.name if owner.last_action else '-'}"
            )
            self.screen.blit(self.small.render(line[:120], True, (255, 240, 180)), (12, 55))
        elif self.show_info:
            self.screen.blit(
                self.small.render(
                    "ESPACE pause · N pas à pas · R reset · I infos", True, (180, 180, 180)
                ),
                (12, 55),
            )

        pygame.display.flip()

    def tick(self, fps: int) -> None:
        self.clock.tick(fps)

    def close(self) -> None:
        pygame.quit()
