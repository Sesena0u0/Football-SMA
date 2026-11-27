"""Modèle de football et orchestration (Mesa).

Le modèle gère :

- l'espace continu et la formation des deux équipes ;
- la possession, les passes, les tirs, les buts et les remises en jeu ;
- le bus de messages (livraison au tick suivant) ;
- les récompenses TP5, les compteurs micro/macro et la collecte Mesa ;
- la trace d'explicabilité.

Il n'importe **jamais** pygame : le rendu est un observateur externe.
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

import mesa
from mesa.datacollection import DataCollector
from mesa.space import ContinuousSpace

from .agents import PlayerAgent
from .ball import Ball
from .config import SimConfig
from .messages import MessageBus
from .planning import PlannedAction
from . import duels, goalkeeper as goalkeeper_module, kick, tactics


class SoccerModel(mesa.Model):
    def __init__(self, config: SimConfig | None = None, seed: int | None = None) -> None:
        cfg = config or SimConfig()
        if seed is not None:
            cfg.seed = seed
        if cfg.seed is None:
            cfg.seed = random.randrange(1, 1_000_000)
        super().__init__(seed=cfg.seed)

        self.cfg = cfg
        self.prng = random.Random(cfg.seed)
        self.space = ContinuousSpace(cfg.width, cfg.height, torus=False)

        # --- état du match ------------------------------------------------
        self.tick = 0
        self.match_tick = 0
        self.done = False
        self.score: dict[str, int] = {"Red": 0, "Blue": 0}
        self.goal_pause = 0
        self.goal_pause_team: str | None = None
        self.goal_side: str | None = None
        self.net_impulse = 0.0
        self.net_phase = 0
        self.net_center_y = cfg.height / 2.0
        self.kickoff_team = "Red"
        self.match_rewards: dict[str, float] = {"Red": 0.0, "Blue": 0.0}
        self.possession_ticks: dict[str, int] = {"Red": 0, "Blue": 0, "None": 0}
        self.stats: defaultdict[str, int] = defaultdict(int)
        self.shot_quality_sum = 0.0
        self.goal_events: list[dict[str, Any]] = []

        # --- agents -------------------------------------------------------
        self.players: list[PlayerAgent] = []
        self.team_players: dict[str, list[PlayerAgent]] = {"Red": [], "Blue": []}
        self.ball = Ball(self)
        self.space.place_agent(self.ball, (cfg.width / 2.0, cfg.height / 2.0))
        self._create_teams()

        # --- communication / coordination --------------------------------
        self.bus = MessageBus()
        self.active_pass: dict[str, Any] | None = None
        self.last_owner: PlayerAgent | None = None
        self.team_plans: list[PlannedAction] = []
        self.pass_patterns: defaultdict[tuple[int, int], list[int]] = defaultdict(list)
        self.last_shot_tick = 0

        # --- explicabilité ------------------------------------------------
        self.trace: list[dict[str, Any]] = []

        self.datacollector = DataCollector(
            model_reporters={
                "tick": lambda m: m.match_tick,
                "score_red": lambda m: m.score["Red"],
                "score_blue": lambda m: m.score["Blue"],
                "passes": lambda m: m.stats["passes_attempted"],
                "successful_passes": lambda m: m.stats["passes_completed"],
                "replans": lambda m: m.stats["replans"],
                "messages": lambda m: m.stats["messages"],
                "possession_red": lambda m: m.possession_ticks["Red"],
                "possession_blue": lambda m: m.possession_ticks["Blue"],
            },
            agent_reporters={
                "team": "team",
                "role": "role",
                "intention": "intention",
                "last_action": lambda a: a.last_action.name
                if getattr(a, "last_action", None) is not None
                else None,
                "reward": "last_reward",
            },
        )

        self.reset_match(kickoff_team="Red", reset_stats=True, reset_score=True)

    # ================================================================ setup
    def _create_teams(self) -> None:
        cfg = self.cfg
        for team in ("Red", "Blue"):
            if cfg.rosters is not None:
                for index, spec in enumerate(cfg.rosters[team]):
                    home_x, home_y = cfg.resolve_position(team, spec.position)
                    speed = (
                        spec.speed
                        if spec.speed is not None
                        else 0.9 + spec.attributes.pace * 0.024
                    )
                    player = PlayerAgent(
                        self,
                        team=team,
                        role=spec.role,
                        slot=index,
                        home_pos=(home_x, home_y),
                        speed=speed,
                        attributes=spec.attributes,
                        name=spec.name,
                        number=spec.number,
                        player_id=spec.player_id,
                        positions=spec.positions,
                    )
                    self.space.place_agent(player, (home_x, home_y))
                    self.players.append(player)
                    self.team_players[team].append(player)
                continue

            role_slots: defaultdict[str, int] = defaultdict(int)
            for index, role in enumerate(cfg.role_layout):
                slot = role_slots[role]
                role_slots[role] += 1
                norm_x, norm_y = cfg.formation[role][slot]
                if team == "Red":
                    home_x = norm_x * cfg.width
                else:
                    home_x = (1.0 - norm_x) * cfg.width
                home_y = norm_y * cfg.height
                speed = self.prng.uniform(cfg.speed_min, cfg.speed_max)
                if role == "GK":
                    speed *= 0.8
                player = PlayerAgent(
                    self,
                    team=team,
                    role=role,
                    slot=index,
                    home_pos=(home_x, home_y),
                    speed=speed,
                )
                self.space.place_agent(player, (home_x, home_y))
                self.players.append(player)
                self.team_players[team].append(player)

    def reset_match(
        self,
        kickoff_team: str | None = None,
        reset_stats: bool = False,
        reset_score: bool = False,
    ) -> None:
        """Nouveau match (ou nouveau kickoff). Conserve les tables Q."""
        if reset_score:
            self.score = {"Red": 0, "Blue": 0}
            self.goal_events.clear()
        if reset_stats:
            self.stats = defaultdict(int)
            self.shot_quality_sum = 0.0
            self.match_rewards = {"Red": 0.0, "Blue": 0.0}
            self.possession_ticks = {"Red": 0, "Blue": 0, "None": 0}

        self.match_tick = 0
        self.done = False
        self.cfg.sides_swapped = False
        self.goal_pause = 0
        self.goal_pause_team = None
        self.goal_side = None
        self.net_impulse = 0.0
        self.net_phase = 0
        self.net_center_y = self.cfg.height / 2.0
        self.bus.clear()
        self.active_pass = None
        self.last_owner = None
        self.team_plans = []
        self.pass_patterns.clear()
        self.last_shot_tick = 0
        self._setup_kickoff(kickoff_team or self.kickoff_team)

    def kickoff(self, team: str) -> None:
        """Remise au centre sans effacer le score ni les statistiques."""
        self._setup_kickoff(team)

    def switch_sides(self) -> None:
        """Change de moitié de terrain à la mi-temps."""
        self.cfg.sides_swapped = not self.cfg.sides_swapped
        for player in self.players:
            player.attack_sign *= -1
            player.home_pos = (
                self.cfg.width - player.home_pos[0],
                player.home_pos[1],
            )
            player.on_reset()
        self.team_plans = []
        self._team_cache_tick = -1
        self._pressing_cache = {}
        self._role_pos_cache = None

    def replace_agent(self, outgoing: PlayerAgent, incoming: PlayerAgent) -> None:
        """Remplace un joueur sur le terrain (changement en cours de match)."""
        team = outgoing.team
        if outgoing in self.players:
            self.players.remove(outgoing)
        if outgoing in self.team_players[team]:
            self.team_players[team].remove(outgoing)
        try:
            self.space.remove_agent(outgoing)
        except Exception:  # pragma: no cover - Mesa tolère mal les doublons
            pass
        if self.ball.owner is outgoing:
            self.ball.owner = None
            self.ball.velocity = [0.0, 0.0]
            self.ball.loose_lock = self.cfg.loose_ball_lock
            self.last_owner = None
        self.players.append(incoming)
        self.team_players[team].append(incoming)
        self.space.place_agent(incoming, incoming.home_pos)
        self.team_plans = []
        self._team_cache_tick = -1
        self._pressing_cache = {}
        self._role_pos_cache = None

    def _setup_kickoff(self, kickoff_team: str) -> None:
        cfg = self.cfg
        self.kickoff_team = kickoff_team

        for player in self.players:
            player.on_reset()
            self.space.move_agent(player, player.home_pos)

        self.space.move_agent(self.ball, (cfg.width / 2.0, cfg.height / 2.0))
        self.ball.owner = None
        self.ball.velocity = [0.0, 0.0]
        self.ball.kick_cooldown = 0
        self.ball.last_touch = None
        self.ball.last_kick_context = None
        self.ball.is_shot = False
        self.ball.shot_target = None
        self.active_pass = None
        self.last_owner = None

        carrier = next(
            (
                player
                for player in self.team_players[kickoff_team]
                if player.role == "MID"
            ),
            None,
        )
        if carrier is None:
            carrier = next(
                (
                    player
                    for player in self.team_players[kickoff_team]
                    if player.role == "FWD"
                ),
                None,
            )
        if carrier is None:
            carrier = next(
                (
                    player
                    for player in self.team_players[kickoff_team]
                    if player.role != "GK"
                ),
                self.team_players[kickoff_team][0],
            )
        position = (
            cfg.width / 2.0 - carrier.attack_sign * 20.0,
            cfg.height / 2.0,
        )
        self.space.move_agent(carrier, position)
        self.ball.attach_to(carrier)
        self._attach_ball_to_owner()
        self.last_owner = carrier

    # ================================================================= step
    def step(self) -> None:
        if self.done:
            return
        self.tick += 1
        self.match_tick += 1

        if self.goal_pause > 0:
            self._step_goal_pause()
            if self.match_tick >= self.cfg.max_ticks:
                self.done = True
            return

        # Messages du tick précédent.
        self.bus.deliver(self.players)

        order = list(self.players)
        self.prng.shuffle(order)
        for player in order:
            player.step()

        self._resolve_overlaps()
        duels.resolve_duels(self)
        self._step_ball()

        owner = self.ball.owner
        self.possession_ticks[owner.team if owner is not None else "None"] += 1

        if (
            self.cfg.collect_data
            and self.match_tick % max(1, self.cfg.collect_interval) == 0
        ):
            self.datacollector.collect(self)

        if self.match_tick >= self.cfg.max_ticks:
            self.done = True

    # ============================================================== physique
    def _clamp_pos(self, x: float, y: float, radius: float) -> tuple[float, float]:
        cfg = self.cfg
        return (
            max(radius, min(cfg.width - radius, x)),
            max(radius, min(cfg.height - radius, y)),
        )

    def _resolve_overlaps(self) -> None:
        players = self.players
        for i, first in enumerate(players):
            for second in players[i + 1 :]:
                dx = second.pos[0] - first.pos[0]
                dy = second.pos[1] - first.pos[1]
                distance = math.hypot(dx, dy)
                minimum = first.radius + second.radius
                if distance < 1e-6:
                    dx, dy, distance = 1.0, 0.0, 1.0
                if distance < minimum:
                    push = (minimum - distance) / 2.0
                    nx = dx / distance * push
                    ny = dy / distance * push
                    first_pos = self._clamp_pos(
                        first.pos[0] - nx, first.pos[1] - ny, first.radius
                    )
                    second_pos = self._clamp_pos(
                        second.pos[0] + nx, second.pos[1] + ny, second.radius
                    )
                    self.space.move_agent(first, first_pos)
                    self.space.move_agent(second, second_pos)

    def _attach_ball_to_owner(self) -> None:
        owner = self.ball.owner
        if owner is None:
            return
        offset = owner.attack_sign * (owner.radius + self.ball.radius - 3.0)
        position = self._clamp_pos(
            owner.pos[0] + offset, owner.pos[1], self.ball.radius
        )
        self.space.move_agent(self.ball, position)

    def _resolve_tackles(self) -> None:
        """Ancien nom conservé : délègue au module de duels réalistes."""
        duels.resolve_duels(self)

    def gk_claim(self, goalkeeper: PlayerAgent, is_save: bool = False) -> None:
        ball = self.ball
        # Les mains ne sont autorisées que dans la surface.
        if not goalkeeper_module.in_own_box(goalkeeper, ball.pos):
            self.gk_block(goalkeeper)
            return
        ball.attach_to(goalkeeper)
        goalkeeper.gk_state = "HOLD"
        goalkeeper.gk_hold = 6
        goalkeeper.gk_timer = 0
        if is_save:
            goalkeeper.gk_anim_ticks = 8
            goalkeeper.gk_save_type = "catch"
        self.last_owner = goalkeeper
        self.active_pass = None
        self.stats["captures"] += 1
        self._attach_ball_to_owner()

    def gk_block(self, goalkeeper: PlayerAgent) -> None:
        """Blocage aux pieds/corps hors de la surface, sans utiliser les mains."""
        ball = self.ball
        away = 1.0 if goalkeeper.team == "Red" else -1.0
        ball.owner = None
        ball.is_shot = False
        ball.shot_target = None
        ball.last_touch = goalkeeper
        ball.loose_lock = 1
        ball.kick_cooldown = 2
        ball.velocity = [away * 5.0, self.prng.uniform(-1.0, 1.0)]
        self.stats["gk_blocks"] += 1
        self.last_owner = None

    def gk_parry(self, goalkeeper: PlayerAgent) -> None:
        ball = self.ball
        away = 1.0 if goalkeeper.team == "Red" else -1.0
        contact = ball.pos[1] - goalkeeper.pos[1]
        side = 1.0 if contact >= 0.0 else -1.0
        if abs(contact) < 8.0:
            side = self.prng.choice((-1.0, 1.0))
        speed = max(7.0, min(16.0, ball.speed() * 0.58))
        # Une parade latérale part vers l'extérieur ; une parade centrale
        # repousse davantage devant le but.
        lateral = speed * (0.35 + 0.35 * min(1.0, abs(contact) / 30.0))
        ball.owner = None
        ball.last_touch = goalkeeper
        ball.is_shot = False
        ball.shot_target = None
        ball.velocity = [
            away * speed * 0.85,
            side * lateral + self.prng.uniform(-0.8, 0.8),
        ]
        ball.kick_cooldown = 2
        goalkeeper.gk_state = "DIVE"
        goalkeeper.gk_timer = 4
        goalkeeper.gk_recover = 30
        goalkeeper.gk_anim_ticks = 12
        goalkeeper.gk_save_type = "parry"
        goalkeeper.gk_dive_dir = 1 if contact >= 0 else -1
        self.last_owner = goalkeeper
        self.stats["parries"] += 1

    def _goalkeeper_intervention(self, nx: float, ny: float) -> bool:
        """Un gardien peut capter ou parer un ballon proche de sa cage."""
        ball = self.ball
        if ball.owner is not None or ball.loose_lock > 0:
            return False
        if (
            ball.last_touch is not None
            and ball.last_touch.role == "GK"
            and ball.kick_cooldown > 0
        ):
            return False
        cfg = self.cfg
        if nx <= 100.0:
            team = "Red"
            goal_x = 0.0
        elif nx >= cfg.width - 100.0:
            team = "Blue"
            goal_x = cfg.width
        else:
            return False

        goalkeeper = next(
            (p for p in self.team_players[team] if p.role == "GK"), None
        )
        if goalkeeper is None or goalkeeper.gk_distribute_cooldown > 0:
            return False

        lying = goalkeeper.gk_state == "GET_UP"
        dx = abs(nx - goalkeeper.pos[0])
        dy = abs(ny - goalkeeper.pos[1])
        diving = goalkeeper.gk_state == "DIVE"
        # Le plongeon allonge le gardien latéralement (axe y), pas vers l'avant.
        if lying:
            reach_x, reach_y = 14.0, 46.0
        elif diving:
            reach_x, reach_y = 20.0, 52.0
        else:
            reach_x, reach_y = 22.0, 24.0
        if dx > reach_x or dy > reach_y:
            return False

        attrs = goalkeeper.attributes
        speed = ball.speed()
        if ball.is_shot:
            chance = (
                0.06
                + 0.42 * (attrs.reflexes / 100.0)
                + 0.18 * (attrs.diving / 100.0)
                + 0.16 * (attrs.handling / 100.0)
                + 0.10 * (attrs.gk_positioning / 100.0)
            )
            if diving:
                chance += 0.10
            if lying:
                chance -= 0.14
            if speed > 18.0:
                chance -= 0.12
            chance = max(0.05, min(0.93, chance))
            # Contact réel : si le ballon est dans le corps du gardien, il ne
            # peut pas traverser sans déviation.
            contact = dx <= reach_x * 0.62 and dy <= reach_y * 0.62
            if contact or self.prng.random() < chance:
                self.stats["saves"] += 1
                # Positionne le ballon au point de contact pour rendre le
                # rebond/capture visible dans le rendu.
                contact_pos = (
                    max(ball.radius, min(cfg.width - ball.radius, nx)),
                    max(ball.radius, min(cfg.height - ball.radius, ny)),
                )
                self.space.move_agent(ball, contact_pos)
                if not diving:
                    if ny > goalkeeper.pos[1] + 4.0:
                        goalkeeper.gk_dive_dir = 1
                    elif ny < goalkeeper.pos[1] - 4.0:
                        goalkeeper.gk_dive_dir = -1
                    else:
                        goalkeeper.gk_dive_dir = 0
                # Une balle facile se capte ; une balle tendue se repousse.
                edge = max(dx / reach_x, dy / reach_y)
                easy = edge <= 0.62 and speed <= 18.0
                catch_chance = 0.55 + 0.40 * (attrs.handling / 100.0)
                if easy and speed < 8.0 and edge < 0.60:
                    self.gk_claim(goalkeeper, is_save=True)
                elif easy and self.prng.random() < catch_chance:
                    self.gk_claim(goalkeeper, is_save=True)
                elif speed < 14.0 and edge < 0.82 and self.prng.random() < 0.65:
                    self.gk_claim(goalkeeper, is_save=True)
                else:
                    self.gk_parry(goalkeeper)
                return True
            return False

        if speed < 12.0 or self.prng.random() < 0.70:
            self.stats["gk_claims"] += 1
            self.gk_claim(goalkeeper)
            return True
        return False

    def _update_ball_control(self, owner: PlayerAgent) -> bool:
        """Le ballon reste libre : le porteur le pousse par petites touches."""
        ball = self.ball
        cfg = self.cfg
        if owner.role == "GK" and owner.gk_state == "HOLD":
            # Exception : le gardien tient le ballon à la main.
            self._attach_ball_to_owner()
            return True

        speed = math.hypot(*owner.velocity)
        if speed > 0.05:
            direction = (owner.velocity[0] / speed, owner.velocity[1] / speed)
        else:
            direction = (float(owner.attack_sign), 0.0)
        offset = cfg.dribble_offset + 0.05 * owner.attributes.dribbling
        desired = (
            owner.pos[0] + direction[0] * offset,
            owner.pos[1] + direction[1] * offset,
        )
        distance_to_owner = math.hypot(
            ball.pos[0] - owner.pos[0], ball.pos[1] - owner.pos[1]
        )
        if distance_to_owner > cfg.control_loss_distance:
            ball.owner = None
            ball.last_touch = owner
            self.stats["lost_control"] += 1
            return False

        if ball.touch_cooldown <= 0 and distance_to_owner <= cfg.dribble_reach:
            dx = desired[0] - ball.pos[0]
            dy = desired[1] - ball.pos[1]
            distance = math.hypot(dx, dy)
            if distance > 0.5:
                max_speed = owner.movement_speed() * cfg.dribble_speed_factor
                desired_speed = min(max_speed, max(1.0, distance * 0.65))
                desired_vx = dx / distance * desired_speed
                desired_vy = dy / distance * desired_speed
                control = 0.30 + 0.45 * (owner.attributes.ball_control / 100.0)
                ball.velocity = [
                    ball.velocity[0] + (desired_vx - ball.velocity[0]) * control,
                    ball.velocity[1] + (desired_vy - ball.velocity[1]) * control,
                ]
                ball.touch_cooldown = cfg.touch_cooldown
                ball.last_touch = owner
        return True

    def _step_ball(self) -> None:
        ball = self.ball
        if ball.kick_cooldown > 0:
            ball.kick_cooldown -= 1
        if ball.loose_lock > 0:
            ball.loose_lock -= 1
        if ball.touch_cooldown > 0:
            ball.touch_cooldown -= 1

        owner = ball.owner
        if owner is not None:
            if owner.role == "GK" and owner.gk_state == "HOLD":
                self._attach_ball_to_owner()
                self._check_shot_zone(owner)
                return
            self._update_ball_control(owner)
            if ball.owner is not None:
                self._check_shot_zone(ball.owner)

        cfg = self.cfg
        x, y = ball.pos
        vx, vy = ball.velocity
        nx = x + vx
        ny = y + vy

        # Le gardien peut intercepter/capter le ballon avant la ligne.
        if self._goalkeeper_intervention(nx, ny):
            return

        # But côté gauche / côté droit : l'équipe qui attaque ce but marque.
        # Après la mi-temps, les côtés sont inversés via cfg.sides_swapped.
        left_scorer = "Red" if cfg.opponent_goal_x("Red") <= 0.0 else "Blue"
        right_scorer = "Red" if cfg.opponent_goal_x("Red") >= cfg.width else "Blue"
        if nx <= 0.0:
            if cfg.goal_top <= ny <= cfg.goal_bottom:
                self._score_goal(left_scorer)
                return
            nx = ball.radius
            vx = -vx * ball.restitution
        elif nx >= cfg.width:
            if cfg.goal_top <= ny <= cfg.goal_bottom:
                self._score_goal(right_scorer)
                return
            nx = cfg.width - ball.radius
            vx = -vx * ball.restitution

        if ny - ball.radius <= 0.0:
            ny = ball.radius
            vy = -vy * ball.restitution
        elif ny + ball.radius >= cfg.height:
            ny = cfg.height - ball.radius
            vy = -vy * ball.restitution

        ball.velocity = [
            vx * ball.friction * (1.0 - ball.drag),
            vy * ball.friction * (1.0 - ball.drag),
        ]
        if abs(ball.velocity[0]) < 0.05:
            ball.velocity[0] = 0.0
        if abs(ball.velocity[1]) < 0.05:
            ball.velocity[1] = 0.0

        self.space.move_agent(ball, (nx, ny))

        # Capture : le joueur le plus proche dans le rayon de contrôle.
        if ball.owner is not None:
            return
        if ball.kick_cooldown > 0 or ball.loose_lock > 0:
            return
        nearest = None
        best_distance = cfg.control_radius
        for player in self.players:
            if player is ball.last_touch and ball.kick_cooldown > 0:
                continue
            if player.control_cooldown > 0:
                continue
            if player.duel_state in ("STUMBLE", "FALL"):
                continue
            distance = math.hypot(
                player.pos[0] - ball.pos[0], player.pos[1] - ball.pos[1]
            )
            if distance <= best_distance:
                best_distance = distance
                nearest = player
        if nearest is not None:
            self._capture(nearest)

    def _check_shot_zone(self, owner: PlayerAgent) -> None:
        if owner.progress >= 0.66 and not getattr(owner, "was_advanced", False):
            owner.was_advanced = True
            self.add_reward(
                owner,
                self.cfg.rewards["shot_zone_entry"],
                state=owner.last_rl_state,
                action=owner.last_action_name or "DRIBBLE",
            )
        elif owner.progress < 0.55:
            owner.was_advanced = False

    # ============================================================== ballon
    def _kick_ball(
        self,
        kicker: PlayerAgent,
        target: tuple[float, float],
        speed: float,
        kind: str,
    ) -> None:
        ball = self.ball
        dx = target[0] - ball.pos[0]
        dy = target[1] - ball.pos[1]
        distance = math.hypot(dx, dy)
        if distance < 1e-6:
            dx, dy, distance = float(kicker.attack_sign), 0.0, 1.0
        ball.owner = None
        ball.last_touch = kicker
        ball.last_kick_context = (kicker.last_rl_state, "PASS" if kind == "pass" else "SHOOT")
        ball.kick_cooldown = self.cfg.kick_cooldown
        ball.loose_lock = 0
        ball.is_shot = False
        ball.shot_target = None
        ball.velocity = [dx / distance * speed, dy / distance * speed]
        self.last_owner = kicker

    def pass_ball(
        self,
        passer: PlayerAgent,
        target: PlayerAgent,
        pass_type: str | None = None,
        target_point: tuple[float, float] | None = None,
    ) -> None:
        ball = self.ball
        if target_point is None:
            # Anticipe le déplacement de la cible (passe « en avant » du receveur).
            lead = {
                "through": 9.0,
                "long": 7.0,
                "lofted": 8.0,
                "short": 3.0,
                "back": 2.0,
                "sideways": 3.0,
                "cross": 6.0,
            }.get(pass_type or "short", 4.0)
            target_point = (
                target.pos[0] + (target.pos[0] - target.prev_pos[0]) * lead,
                target.pos[1] + (target.pos[1] - target.prev_pos[1]) * lead,
            )

        distance = math.hypot(target_point[0] - ball.pos[0], target_point[1] - ball.pos[1])
        pass_type = pass_type or ("long" if distance >= 260 else "short")
        speed = kick.pass_speed(passer, distance, pass_type, self)
        if target.role == "GK":
            speed *= 0.9
        error = kick.direction_error(
            passer, passer.pressure, pass_type, distance, self.prng
        )
        aim = kick.rotate_towards(tuple(ball.pos), target_point, error)

        start_x = ball.pos[0]
        self._kick_ball(passer, aim, speed, "pass")
        self.ball.is_shot = False
        self.ball.shot_target = None
        self.stats["passes_attempted"] += 1
        self.active_pass = {
            "passer": passer,
            "passer_id": passer.unique_id,
            "intended_id": target.unique_id,
            "start_x": start_x,
            "tick": self.match_tick,
            "state": passer.last_rl_state,
            "target_point": aim,
            "pass_type": pass_type,
            "arrival_tick": self.match_tick
            + max(1, int(distance / max(1.0, speed)) + 2),
        }
        self._record_pass_pattern(passer, target, pass_type)

        recent_targets = getattr(passer, "recent_pass_targets", None)
        if recent_targets is None:
            passer.recent_pass_targets = []
            recent_targets = passer.recent_pass_targets
        recent_targets.append(target.unique_id)
        del recent_targets[:-6]
        recent_types = getattr(passer, "recent_pass_types", None)
        if recent_types is None:
            passer.recent_pass_types = []
            recent_types = passer.recent_pass_types
        recent_types.append(pass_type)
        del recent_types[:-6]

        passed_to = target.unique_id
        passer.pass_confirmed_by = None
        passer.team_plan = []
        passer.beliefs.revise(
            "last_pass_target", passed_to, "self", self.match_tick, 1.0
        )
        passer.beliefs.revise(
            "last_pass_type", pass_type, "self", self.match_tick, 1.0
        )

    def shoot_ball(self, shooter: PlayerAgent) -> None:
        quality = tactics.shot_quality(self, shooter)
        target = shooter._shoot_target()
        distance = math.hypot(target[0] - self.ball.pos[0], target[1] - self.ball.pos[1])
        speed = kick.shot_speed(shooter, self)
        error = kick.direction_error(
            shooter, shooter.pressure, "shot", distance, self.prng
        )
        aim = kick.rotate_towards(tuple(self.ball.pos), target, error)
        self._kick_ball(shooter, aim, speed, "shot")
        self.ball.is_shot = True
        self.ball.shot_target = aim
        self.ball.shot_tick = self.match_tick
        self.ball.shot_distance = distance
        self.last_shot_tick = self.match_tick
        self.stats["shots"] += 1
        self.stats["xg_sum"] += quality.xg
        self.stats["shot_distance_sum"] += distance
        self.active_pass = None
        shooter.last_shot_distance = distance
        shooter.last_shot_xg = quality.xg
        if distance > 280.0:
            self.stats["bad_shots"] += 1
            self.add_reward(
                shooter,
                self.cfg.rewards["long_shot_miss"],
                state=shooter.last_rl_state,
                action="SHOOT",
            )
        elif quality.xg < 0.08:
            self.stats["bad_shots"] += 1
            self.add_reward(
                shooter,
                self.cfg.rewards["bad_shot"],
                state=shooter.last_rl_state,
                action="SHOOT",
            )

    def _capture(self, player: PlayerAgent) -> None:
        ball = self.ball
        if ball.loose_lock > 0 or player.control_cooldown > 0:
            return
        if player.duel_state in ("STUMBLE", "FALL"):
            return
        if player.role == "GK":
            if player.gk_distribute_cooldown > 0:
                return
            if ball.last_touch is player and ball.kick_cooldown > 0:
                return
            # Un tir non stoppé ne doit pas être « aimanté » par le gardien.
            if ball.is_shot:
                return
            self.gk_claim(player)
            return
        ball.is_shot = False
        ball.shot_target = None
        previous_owner = self.last_owner
        pass_info = self.active_pass

        # Première touche : un ballon trop rapide peut échapper au contrôle.
        speed = ball.speed()
        first_touch = player.attributes.first_touch / 100.0
        composure = player.attributes.composure / 100.0
        control_chance = (
            0.65
            + 0.28 * first_touch
            + 0.07 * composure
            - min(0.30, speed * 0.012)
        )
        if player.pressure == "HIGH":
            control_chance -= 0.10
        if self.prng.random() > max(0.08, min(0.96, control_chance)):
            self.stats["failed_controls"] += 1
            ball.velocity = [
                ball.velocity[0] * 0.35 + self.prng.uniform(-1.5, 1.5),
                ball.velocity[1] * 0.35 + self.prng.uniform(-1.5, 1.5),
            ]
            ball.loose_lock = 2
            player.control_cooldown = 2
            return

        if pass_info is not None:
            passer: PlayerAgent = pass_info["passer"]
            if player.team == passer.team:
                self.stats["passes_completed"] += 1
                if player.progress > passer.progress + 0.03:
                    self.stats["passes_progressive"] += 1
                    reward = self.cfg.rewards["pass_progressive"]
                else:
                    reward = self.cfg.rewards["pass_success"]
                self.add_reward(
                    passer,
                    reward,
                    state=pass_info["state"],
                    action="PASS",
                )
                receiver_quality = player.shot_quality().xg
                if receiver_quality >= 0.12:
                    self.stats["key_passes"] += 1
                    self.add_reward(
                        passer,
                        self.cfg.rewards["key_pass"],
                        state=pass_info["state"],
                        action="PASS",
                    )
            else:
                self.stats["interceptions"] += 1
                self.stats["ball_losses"] += 1
                self.add_reward(
                    passer,
                    self.cfg.rewards["ball_loss"],
                    state=pass_info["state"],
                    action="PASS",
                )
            self.active_pass = None
        elif previous_owner is not None and previous_owner.team != player.team:
            self.stats["ball_losses"] += 1
            self.add_reward(
                previous_owner,
                self.cfg.rewards["ball_loss"],
                state=previous_owner.last_rl_state,
                action=previous_owner.last_action_name,
            )

        ball.owner = player
        ball.velocity = [ball.velocity[0] * 0.10, ball.velocity[1] * 0.10]
        ball.kick_cooldown = 0
        ball.loose_lock = 0
        ball.touch_cooldown = 0
        ball.last_touch = player
        player.control_cooldown = self.cfg.control_cooldown
        self.last_owner = player
        self.stats["captures"] += 1

    def _score_goal(self, team: str) -> None:
        cfg = self.cfg
        self.score[team] += 1
        self.stats["goals"] += 1
        self.stats["shots_on_target"] += 1

        scorer = self.ball.last_touch
        if scorer is not None and scorer.team == team:
            context = self.ball.last_kick_context
            reward_state, reward_action = (
                context if context is not None else (scorer.last_rl_state, "SHOOT")
            )
            self.add_reward(
                scorer,
                cfg.rewards["goal"],
                state=reward_state,
                action=reward_action,
            )
            for mate in self.team_players[team]:
                if mate is not scorer:
                    self.add_reward(
                        mate,
                        cfg.rewards["goal_team_bonus"],
                        credit=False,
                    )

        self.goal_events.append(
            {
                "tick": self.match_tick,
                "team": team,
                "score_red": self.score["Red"],
                "score_blue": self.score["Blue"],
                "scorer_id": scorer.unique_id if scorer is not None else None,
                "scorer_name": scorer.display_name if scorer is not None else "",
                "scorer_number": scorer.number if scorer is not None else 0,
                "positions": {
                    player.unique_id: (float(player.pos[0]), float(player.pos[1]))
                    for player in self.players
                },
                "ball_pos": (float(self.ball.pos[0]), float(self.ball.pos[1])),
            }
        )

        conceding = "Blue" if team == "Red" else "Red"

        # Le ballon reste dans le filet : on ne remet pas tout de suite au
        # centre. Il conserve sa vitesse, le filet va l'absorber.
        depth = cfg.goal_depth
        speed = self.ball.speed()
        self.ball.owner = None
        self.ball.is_shot = False
        self.ball.loose_lock = 999
        # Le ballon est déjà derrière la ligne ; on le garde dedans et on
        # laisse la physique du filet faire le reste.
        if cfg.opponent_goal_x(team) >= cfg.width:
            net_x = max(cfg.width, float(self.ball.pos[0]))
        else:
            net_x = min(0.0, float(self.ball.pos[0]))
        net_y = max(
            cfg.goal_top + self.ball.radius,
            min(cfg.goal_bottom - self.ball.radius, self.ball.pos[1]),
        )
        # Le filet est hors du terrain Mesa : on positionne le ballon
        # directement (la grille spatiale ne gère pas cette zone).
        self.ball.pos = (net_x, net_y)
        self.ball.velocity = [
            self.ball.velocity[0] * 0.90,
            self.ball.velocity[1] * 0.90,
        ]

        self.goal_side = team
        self.goal_pause = max(1, cfg.goal_pause_ticks)
        self.goal_pause_team = conceding
        self.net_impulse = max(0.25, min(1.8, speed / 14.0))
        self.net_phase = 0
        self.net_center_y = net_y
        self.net_depth = depth

    def _step_goal_pause(self) -> None:
        """Physique du ballon dans le filet jusqu'à la remise en jeu."""
        cfg = self.cfg
        ball = self.ball
        depth = cfg.goal_depth
        radius = ball.radius
        if self.goal_side is not None and cfg.opponent_goal_x(self.goal_side) >= cfg.width:
            # x = width : ligne de but ; x = width + depth : fond du filet.
            front_x = cfg.width
            back_x = cfg.width + depth
            sign = 1.0
        else:
            front_x = 0.0
            back_x = -depth
            sign = -1.0
        y_min = cfg.goal_top + radius * 0.5
        y_max = cfg.goal_bottom - radius * 0.5

        x, y = ball.pos
        vx, vy = ball.velocity
        x += vx
        y += vy

        # Fond du filet : le ballon est retenu, il ne sort pas derrière.
        if sign > 0:
            if x > back_x - radius * 0.5:
                x = back_x - radius * 0.5
                vx = -abs(vx) * 0.30
            # Le filet ne le laisse pas repasser la ligne pendant la pause.
            if x < front_x:
                x = front_x
                vx = abs(vx) * 0.30
        else:
            if x < back_x + radius * 0.5:
                x = back_x + radius * 0.5
                vx = abs(vx) * 0.30
            if x > front_x:
                x = front_x
                vx = -abs(vx) * 0.30

        # Côtés du filet.
        if y < y_min:
            y = y_min
            vy = abs(vy) * 0.30
        elif y > y_max:
            y = y_max
            vy = -abs(vy) * 0.30

        ball.velocity = [vx * 0.94, vy * 0.94]
        # Le ballon est derrière la ligne, hors de la grille Mesa.
        ball.pos = (x, y)

        # Le filet ondule puis se calme.
        self.net_phase += 1
        self.net_impulse *= 0.965
        if self.net_impulse < 0.02:
            self.net_impulse = 0.0
        self.net_center_y = y
        self.goal_pause -= 1
        if self.goal_pause <= 0:
            team = self.goal_pause_team or "Red"
            self._setup_kickoff(team)
            self.goal_pause = 0
            self.goal_side = None
            self.net_impulse = 0.0

    # ============================================================ rewards
    def add_reward(
        self,
        player: PlayerAgent,
        amount: float,
        credit: bool = True,
        state: Any | None = None,
        action: str | None = None,
    ) -> None:
        self.match_rewards[player.team] += amount
        player.last_reward += amount
        if (
            credit
            and self.cfg.training
            and player.learner is not None
            and amount != 0.0
        ):
            reward_state = state if state is not None else player.last_rl_state
            reward_action = action or player.last_action_name
            if reward_state is not None and reward_action is not None:
                player.learner.update(
                    reward_state,
                    reward_action,
                    amount,
                    player.rl_state(),
                )
                self.stats["q_updates"] += 1

    # ============================================================== utils
    def nearest_player(
        self,
        position: tuple[float, float],
        team: str | None = None,
        exclude: PlayerAgent | None = None,
    ) -> tuple[PlayerAgent | None, float]:
        best = None
        best_distance = float("inf")
        for player in self.players:
            if player is exclude:
                continue
            if team is not None and player.team != team:
                continue
            distance = math.hypot(
                player.pos[0] - position[0], player.pos[1] - position[1]
            )
            if distance < best_distance:
                best_distance = distance
                best = player
        return best, best_distance

    def player_by_id(self, identity: int | None) -> PlayerAgent | None:
        if identity is None:
            return None
        for player in self.players:
            if player.unique_id == identity:
                return player
        return None

    def get_ball_owner(self) -> PlayerAgent | None:
        return self.ball.owner

    @property
    def attack_urgency(self) -> float:
        """0 → patience, 1 → équipe qui cherche absolument à tirer."""
        return max(0.0, min(1.0, (self.match_tick - self.last_shot_tick) / 150.0))

    def _record_pass_pattern(
        self, passer: PlayerAgent, target: PlayerAgent, pass_type: str
    ) -> None:
        key = (passer.unique_id, target.unique_id)
        self.pass_patterns[key].append(self.match_tick)
        history = [tick for tick in self.pass_patterns[key] if self.match_tick - tick <= 60]
        self.pass_patterns[key] = history

    def pass_pattern_penalty(
        self, passer: PlayerAgent, target: PlayerAgent, pass_type: str
    ) -> float:
        """Pénalise les combinaisons qui se répètent trop souvent."""
        key = (passer.unique_id, target.unique_id)
        history = [
            tick for tick in self.pass_patterns.get(key, []) if self.match_tick - tick <= 50
        ]
        if len(history) >= 3:
            return 0.18
        if len(history) >= 2:
            return 0.10
        if history:
            return 0.04
        return 0.0

    # ============================================================ trace
    def record_trace(self, agent: PlayerAgent, action, module: str) -> None:
        if not self.cfg.record_trace:
            return
        self.trace.append(agent.explain_decision(action, module))
        if len(self.trace) > 30000:
            del self.trace[:5000]

    def export_trace(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            for entry in self.trace:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # ============================================================ metrics
    def summary(self) -> dict[str, Any]:
        passes = self.stats["passes_attempted"]
        completed = self.stats["passes_completed"]
        possession_total = sum(self.possession_ticks.values()) or 1
        return {
            "mode": self.cfg.mode,
            "seed": self.cfg.seed,
            "ticks": self.match_tick,
            "score_red": self.score["Red"],
            "score_blue": self.score["Blue"],
            "goals": self.score["Red"] + self.score["Blue"],
            "passes": passes,
            "passes_completed": completed,
            "passes_progressive": self.stats["passes_progressive"],
            "pass_success": completed / passes if passes else 0.0,
            "pass_progressive_rate": (
                self.stats["passes_progressive"] / completed if completed else 0.0
            ),
            "shots": self.stats["shots"],
            "shots_on_target": self.stats["shots_on_target"],
            "avg_shot_distance": (
                self.stats["shot_distance_sum"] / self.stats["shots"]
                if self.stats["shots"]
                else 0.0
            ),
            "saves": self.stats["saves"],
            "parries": self.stats["parries"],
            "gk_claims": self.stats["gk_claims"],
            "gk_blocks": self.stats["gk_blocks"],
            "xg_sum": self.stats["xg_sum"],
            "xg_avg": self.stats["xg_sum"] / self.stats["shots"] if self.stats["shots"] else 0.0,
            "bad_shots": self.stats["bad_shots"],
            "key_passes": self.stats["key_passes"],
            "tackles": self.stats["tackles"],
            "interceptions": self.stats["interceptions"],
            "ball_losses": self.stats["ball_losses"],
            "captures": self.stats["captures"],
            "lost_control": self.stats["lost_control"],
            "failed_controls": self.stats["failed_controls"],
            "duels": self.stats["duels"],
            "duels_won": self.stats["duels_won"],
            "loose_balls": self.stats["loose_balls"],
            "stumbles": self.stats["stumbles"],
            "falls": self.stats["falls"],
            "replans": self.stats["replans"],
            "plans_created": self.stats["plans_created"],
            "plan_actions": self.stats["plan_actions"],
            "messages": self.stats["messages"],
            "belief_revisions": self.stats["belief_revisions"],
            "intentions_abandoned": self.stats["intentions_abandoned"],
            "intention_changes": self.stats["intention_changes"],
            "plans_invalidated": self.stats["plans_invalidated"],
            "plan_conflicts": self.stats["plan_conflicts"],
            "q_updates": self.stats["q_updates"],
            "possession_red": self.possession_ticks["Red"],
            "possession_blue": self.possession_ticks["Blue"],
            "possession_red_pct": 100.0 * self.possession_ticks["Red"] / possession_total,
            "possession_blue_pct": 100.0 * self.possession_ticks["Blue"] / possession_total,
            "reward_red": self.match_rewards["Red"],
            "reward_blue": self.match_rewards["Blue"],
            "reward_total": self.match_rewards["Red"] + self.match_rewards["Blue"],
        }

    # ============================================================ learning I/O
    def export_q(self) -> dict[str, list[dict[Any, float]]]:
        return {
            team: [dict(player.learner.q) for player in players if player.learner]
            for team, players in self.team_players.items()
        }

    def load_q(self, data: dict[str, list[dict[Any, float]]]) -> None:
        for team, tables in data.items():
            learners = [p.learner for p in self.team_players[team] if p.learner]
            for learner, table in zip(learners, tables):
                learner.load(table)

    def set_epsilon(self, epsilon: float) -> None:
        for player in self.players:
            if player.learner is not None:
                player.learner.set_epsilon(epsilon)
