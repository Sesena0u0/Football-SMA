"""Match lifecycle around the Mesa model: clock, halves, kick-off and goals."""

from __future__ import annotations

import copy
import math
import random
from dataclasses import dataclass, fields, replace
from typing import Any

from ..agents import PlayerAgent
from ..attributes import ATTRIBUTE_DEFAULTS, PlayerAttributes
from ..config import SimConfig
from ..model import SoccerModel
from .clock import MatchClock, TICK_RATE
from .lineup import Lineup
from .teams import PlayerData, TeamData

FIELD_PRESETS: dict[int, tuple[int, int]] = {
    5: (800, 500),
    6: (900, 560),
    7: (1000, 620),
    8: (1100, 680),
    9: (1200, 740),
    10: (1400, 820),
    11: (1600, 900),
}

DIFFICULTIES = ["Amateur", "Semi-pro", "Professional", "World Class", "Legend"]
DIFFICULTY_ATTRIBUTE = {
    "Amateur": 0.90,
    "Semi-pro": 0.95,
    "Professional": 1.00,
    "World Class": 1.05,
    "Legend": 1.10,
}

STATE_PRE_KICKOFF = "PRE_KICKOFF"
STATE_PLAYING = "PLAYING"
STATE_PAUSED = "PAUSED"
STATE_CELEBRATION = "CELEBRATION"
STATE_HALFTIME = "HALFTIME"
STATE_FULLTIME = "FULLTIME"


def _scaled_attributes(attributes: PlayerAttributes, factor: float) -> PlayerAttributes:
    values: dict[str, Any] = {}
    for item in fields(attributes):
        if item.name in ("preferred_foot", "weak_foot"):
            continue
        values[item.name] = int(
            max(1, min(99, round(getattr(attributes, item.name) * factor)))
        )
    values["preferred_foot"] = attributes.preferred_foot
    values["weak_foot"] = attributes.weak_foot
    return PlayerAttributes(**values)


def _ease_out(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1.0 - (1.0 - value) ** 3


@dataclass
class MatchSettings:
    home: TeamData
    away: TeamData
    home_lineup: Lineup
    away_lineup: Lineup
    players_per_team: int = 11
    half_minutes: int = 4
    difficulty: str = "Professional"
    sim_speed: float = 1.0
    camera: str = "follow"
    seed: int | None = None


class Celebration:
    """Goal celebration: scorer jogs to the corner, nearby mates join."""

    def __init__(
        self,
        event: dict[str, Any],
        model: SoccerModel,
        team: TeamData,
        width: float,
        height: float,
    ) -> None:
        self.event = event
        self.team_key = str(event["team"])
        self.team = team
        self.width = width
        self.height = height
        self.start_positions: dict[int, tuple[float, float]] = dict(
            event.get("positions") or {}
        )
        self.ball_start = tuple(event.get("ball_pos") or (width / 2, height / 2))
        scorer_id = event.get("scorer_id")
        scoring_players = [
            player for player in model.players if player.team == self.team_key
        ]
        scorer = next(
            (player for player in scoring_players if player.unique_id == scorer_id),
            scoring_players[0] if scoring_players else None,
        )
        self.scorer_id = scorer.unique_id if scorer is not None else None
        scorer_start = self.start_positions.get(self.scorer_id or -1, (width / 2, height / 2))
        attacking_right = model.cfg.opponent_goal_x(self.team_key) >= width / 2.0
        if attacking_right:
            corner_x = width - 28.0
        else:
            corner_x = 28.0
        corner_y = 28.0 if scorer_start[1] < height / 2.0 else height - 28.0
        self.corner = (corner_x, corner_y)
        self.scorer_name = str(event.get("scorer_name") or self.team.name)
        self.scorer_number = int(event.get("scorer_number") or 0)
        self.elapsed = 0.0
        self.hold = 0.35
        self.party_time = 2.4

        self.targets: dict[int, tuple[float, float]] = {}
        self.delays: dict[int, float] = {}
        self.run_times: dict[int, float] = {}
        direction = 1.0 if attacking_right else -1.0

        def add_target(player: PlayerAgent, target: tuple[float, float], delay: float) -> float:
            start = self.start_positions.get(
                player.unique_id, (player.pos[0], player.pos[1])
            )
            distance = math.hypot(target[0] - start[0], target[1] - start[1])
            # Keep the player's own speed: no teleporting sprint.
            speed_units = max(1.2, player.speed * 45.0)
            run_time = max(1.0, min(4.6, distance / speed_units))
            self.targets[player.unique_id] = target
            self.delays[player.unique_id] = delay
            self.run_times[player.unique_id] = run_time
            return delay + run_time

        longest = 0.0
        if scorer is not None and self.scorer_id is not None:
            longest = max(longest, add_target(scorer, self.corner, 0.0))

        # Only players close to the scorer join the party; others stay around.
        candidates = [
            player
            for player in scoring_players
            if player.unique_id != self.scorer_id and player.role != "GK"
        ]
        candidates.sort(
            key=lambda player: math.hypot(
                player.pos[0] - scorer_start[0], player.pos[1] - scorer_start[1]
            )
        )
        joiners = [
            player
            for player in candidates
            if math.hypot(
                player.pos[0] - scorer_start[0], player.pos[1] - scorer_start[1]
            )
            <= max(230.0, width * 0.22)
        ][:4]
        for index, player in enumerate(joiners):
            side = -1.0 if index % 2 == 0 else 1.0
            offset_x = direction * (30.0 + 14.0 * (index // 2))
            offset_y = side * (22.0 + 6.0 * (index % 3))
            target = (
                max(20.0, min(width - 20.0, self.corner[0] - offset_x)),
                max(20.0, min(height - 20.0, self.corner[1] + offset_y)),
            )
            longest = max(longest, add_target(player, target, 0.35 + 0.16 * index))

        self.total = self.hold + longest + self.party_time

    def skip(self) -> None:
        self.elapsed = self.total

    @property
    def done(self) -> bool:
        return self.elapsed >= self.total

    def update(self, dt: float) -> None:
        self.elapsed = min(self.total, self.elapsed + dt)

    def _progress(self, player_id: int) -> float:
        delay = self.delays.get(player_id, 0.0)
        run_time = self.run_times.get(player_id, 1.0)
        if self.elapsed <= self.hold + delay:
            return 0.0
        return max(0.0, min(1.0, (self.elapsed - self.hold - delay) / run_time))

    def positions(self, model: SoccerModel) -> dict[int, tuple[float, float]]:
        positions: dict[int, tuple[float, float]] = {}
        for player in model.players:
            start = self.start_positions.get(player.unique_id, (player.pos[0], player.pos[1]))
            target = self.targets.get(player.unique_id)
            if target is None:
                # Opponents and teammates who are far away move a little, but stay put.
                phase = (player.unique_id % 17) * 0.7
                sway = 2.6
                positions[player.unique_id] = (
                    start[0] + math.sin(self.elapsed * 0.8 + phase) * sway,
                    start[1] + math.cos(self.elapsed * 0.65 + phase) * sway * 0.6,
                )
                continue
            progress = self._progress(player.unique_id)
            positions[player.unique_id] = (
                start[0] + (target[0] - start[0]) * progress,
                start[1] + (target[1] - start[1]) * progress,
            )
        return positions

    def pose(self, player: PlayerAgent) -> str:
        if player.unique_id not in self.targets:
            return "idle"
        progress = self._progress(player.unique_id)
        if progress < 0.995:
            return "run"
        return "celebrate"

    def camera_target(self, model: SoccerModel) -> tuple[float, float]:
        positions = self.positions(model)
        if self.scorer_id is not None and self.scorer_id in positions:
            return positions[self.scorer_id]
        return self.corner

    def banner_visible(self) -> bool:
        return self.elapsed >= self.hold * 0.5


class MatchSession:
    def __init__(self, settings: MatchSettings) -> None:
        self.settings = settings
        self.rng = random.Random(settings.seed if settings.seed is not None else 20261127)
        self.clock = MatchClock(
            half_minutes=settings.half_minutes,
            added_first=self.rng.randint(60, 150),
            added_second=self.rng.randint(90, 180),
        )
        self.state = STATE_PRE_KICKOFF
        self.celebration: Celebration | None = None
        self.accumulator = 0.0
        self.subs_used = {"Red": 0, "Blue": 0}
        self.subbed_out: dict[str, set[str]] = {"Red": set(), "Blue": set()}
        self.pending_lineups: dict[str, Lineup] = {}
        self.goals_seen = 0
        self.model = self._build_model()
        self.goals_seen = len(self.model.goal_events)
        self.initial_kickoff = self.model.kickoff_team

    # ------------------------------------------------------------- config
    def _build_model(self) -> SoccerModel:
        settings = self.settings
        width, height = FIELD_PRESETS[settings.players_per_team]
        pace_scale = 1.0 + max(0, settings.players_per_team - 5) * 0.012
        difficulty = DIFFICULTY_ATTRIBUTE.get(settings.difficulty, 1.0)

        def roster(lineup: Lineup, team_key: str) -> list:
            specs = []
            for spec in lineup.to_specs():
                attributes = spec.attributes
                if team_key == "Blue" and difficulty != 1.0:
                    attributes = _scaled_attributes(attributes, difficulty)
                speed = None if spec.speed is None else spec.speed * pace_scale
                specs.append(replace(spec, attributes=attributes, speed=speed))
            return specs

        cfg = SimConfig(
            width=float(width),
            height=float(height),
            players_per_team=settings.players_per_team,
            rosters={
                "Red": roster(settings.home_lineup, "Red"),
                "Blue": roster(settings.away_lineup, "Blue"),
            },
            goal_width=float(min(220, 160 + (settings.players_per_team - 5) * 10)),
            speed_min=1.8 * pace_scale,
            speed_max=2.5 * pace_scale,
            pass_speed_min=6.0 * pace_scale,
            pass_speed_max=12.0 * pace_scale,
            shot_speed=15.0 * pace_scale,
            ball_max_speed=30.0 * pace_scale,
            max_ticks=50_000_000,
            mode="hybrid",
            seed=settings.seed,
            collect_data=False,
            record_trace=False,
            learn=False,
            epsilon=0.0,
        )
        return SoccerModel(cfg)

    # -------------------------------------------------------------- state
    @property
    def home_team(self) -> TeamData:
        return self.settings.home

    @property
    def away_team(self) -> TeamData:
        return self.settings.away

    @property
    def score(self) -> dict[str, int]:
        return self.model.score

    @property
    def active(self) -> bool:
        return self.state in (STATE_PLAYING, STATE_CELEBRATION)

    def start_kickoff(self) -> None:
        if self.state == STATE_PRE_KICKOFF:
            self.state = STATE_PLAYING
            self.accumulator = 0.0

    def continue_halftime(self) -> None:
        if self.state != STATE_HALFTIME:
            return
        self.clock.start_second_half()
        self.apply_pending_lineup()
        self.model.switch_sides()
        second_team = "Blue" if self.initial_kickoff == "Red" else "Red"
        self.model.kickoff(second_team)
        self.state = STATE_PRE_KICKOFF
        self.accumulator = 0.0

    def skip_celebration(self) -> None:
        if self.celebration is not None:
            self._finish_celebration()

    def _finish_celebration(self) -> None:
        if self.celebration is None:
            return
        conceding = "Blue" if self.celebration.team_key == "Red" else "Red"
        # Put the players back on their kickoff spots *before* waiting for
        # the user's whistle. The net animation stops here, on purpose.
        self.model.goal_pause = 0
        self.model.goal_side = None
        self.model.goal_pause_team = None
        self.model.net_impulse = 0.0
        self.apply_pending_lineup()
        self.model.kickoff(conceding)
        self.celebration = None
        self.state = STATE_PRE_KICKOFF
        self.accumulator = 0.0

    def toggle_pause(self) -> None:
        if self.state == STATE_PLAYING:
            self.state = STATE_PAUSED
        elif self.state == STATE_PAUSED:
            self.state = STATE_PLAYING

    def pause(self) -> None:
        if self.state == STATE_PLAYING:
            self.state = STATE_PAUSED

    def resume(self) -> None:
        if self.state == STATE_PAUSED:
            self.state = STATE_PLAYING

    def update(self, dt: float) -> None:
        if self.state == STATE_CELEBRATION:
            if self.celebration is not None:
                self.celebration.update(dt)
                # Keep the ball/net alive while the celebration plays.
                if getattr(self.model, "goal_pause", 0) > 0:
                    self.accumulator += dt * TICK_RATE
                    net_steps = min(6, int(self.accumulator))
                    self.accumulator -= net_steps
                    for _ in range(net_steps):
                        if getattr(self.model, "goal_pause", 0) <= 0:
                            break
                        self.model.step()
                if self.celebration.done:
                    self._finish_celebration()
            return
        if self.state != STATE_PLAYING:
            return

        self.accumulator += dt * TICK_RATE * self.settings.sim_speed
        steps = int(self.accumulator)
        if steps > 16:
            steps = 16
        self.accumulator -= steps
        for _ in range(steps):
            before = len(self.model.goal_events)
            self.model.step()
            half_done = self.clock.tick()
            if len(self.model.goal_events) > before:
                event = self.model.goal_events[-1]
                self.goals_seen = len(self.model.goal_events)
                self.celebration = Celebration(
                    event,
                    self.model,
                    self.home_team if event["team"] == "Red" else self.away_team,
                    self.model.cfg.width,
                    self.model.cfg.height,
                )
                self.state = STATE_CELEBRATION
                self.accumulator = 0.0
                return
            if half_done:
                self.clock.finish()
                self.state = STATE_HALFTIME if self.clock.half == 1 else STATE_FULLTIME
                self.accumulator = 0.0
                return

    # ------------------------------------------------------------ helpers
    def display_positions(self) -> dict[int, tuple[float, float]] | None:
        if self.state == STATE_CELEBRATION and self.celebration is not None:
            return self.celebration.positions(self.model)
        return None

    def display_pose(self, player: PlayerAgent) -> str | None:
        if self.state == STATE_CELEBRATION and self.celebration is not None:
            return self.celebration.pose(player)
        return None

    def camera_target(self) -> tuple[float, float] | None:
        if self.state == STATE_CELEBRATION and self.celebration is not None:
            return self.celebration.camera_target(self.model)
        return None

    def celebration_info(self) -> dict[str, Any] | None:
        if self.celebration is None:
            return None
        return {
            "team": self.celebration.team_key,
            "team_name": self.celebration.team.name,
            "scorer": self.celebration.scorer_name,
            "number": self.celebration.scorer_number,
            "minute": self.clock.game_minute_for_tick(int(self.celebration.event["tick"])),
        }

    def clock_text(self) -> str:
        return self.clock.clock_text()

    def added_text(self) -> str:
        return self.clock.added_text()

    def period_text(self) -> str:
        if self.state == STATE_HALFTIME:
            return "HALF TIME"
        if self.state == STATE_FULLTIME:
            return "FULL TIME"
        return self.clock.period_text()

    def possession(self) -> tuple[float, float]:
        red = self.model.possession_ticks.get("Red", 0)
        blue = self.model.possession_ticks.get("Blue", 0)
        total = red + blue
        if total <= 0:
            return 50.0, 50.0
        return 100.0 * red / total, 100.0 * blue / total

    def goal_log(self) -> list[dict[str, Any]]:
        log = []
        for event in self.model.goal_events:
            log.append(
                {
                    "minute": self.clock.game_minute_for_tick(int(event["tick"])),
                    "team": event["team"],
                    "scorer": event.get("scorer_name") or "",
                    "score": f"{event['score_red']}-{event['score_blue']}",
                }
            )
        return log

    def stats(self) -> dict[str, Any]:
        model = self.model
        home_poss, away_poss = self.possession()
        stats = dict(model.stats)
        stats.update(
            {
                "score_red": model.score["Red"],
                "score_blue": model.score["Blue"],
                "possession_red": home_poss,
                "possession_blue": away_poss,
                "xg": round(model.shot_quality_sum, 2),
            }
        )
        return stats

    # ------------------------------------------------------- substitutions
    def has_pending_lineup(self) -> bool:
        return bool(self.pending_lineups)

    def queue_lineup(self, team_key: str, lineup: Lineup) -> str | None:
        """Store a draft lineup and apply it at the next goal/half time."""
        if self.state not in (STATE_PAUSED, STATE_HALFTIME):
            return "Lineup changes can only be prepared when the match is paused."
        current = (
            self.settings.home_lineup
            if team_key == "Red"
            else self.settings.away_lineup
        )
        if lineup.team.team_id != current.team.team_id:
            return "This lineup does not match the selected team."
        incoming = set(lineup.starter_ids) - set(current.starter_ids)
        remaining = 5 - self.subs_used[team_key]
        if incoming & self.subbed_out[team_key]:
            return "A substituted player cannot return."
        if len(incoming) > remaining:
            return f"Only {remaining} substitution(s) remaining."
        if len(lineup.starter_ids) != self.settings.players_per_team:
            return "The lineup is incomplete."
        if len(set(lineup.starter_ids)) != len(lineup.starter_ids):
            return "A player is selected twice."
        if not any(
            "GK" in lineup.team.player(player_id).positions
            for player_id in lineup.starter_ids
        ):
            return "A goalkeeper is required."
        self.pending_lineups[team_key] = copy.deepcopy(lineup)
        return None

    def apply_pending_lineup(self) -> None:
        if not self.pending_lineups:
            return
        model = self.model
        cfg = model.cfg
        for team_key in ("Red", "Blue"):
            draft = self.pending_lineups.get(team_key)
            if draft is None:
                continue
            current = (
                self.settings.home_lineup
                if team_key == "Red"
                else self.settings.away_lineup
            )
            incoming = set(draft.starter_ids) - set(current.starter_ids)
            outgoing = set(current.starter_ids) - set(draft.starter_ids)
            # Rebuild this XI: roles, custom x/y and substitutions are applied
            # in one atomic operation at a stoppage.
            for player in list(model.team_players[team_key]):
                if player in model.players:
                    model.players.remove(player)
                model.team_players[team_key].remove(player)
                try:
                    model.space.remove_agent(player)
                except Exception:
                    pass
                if model.ball.owner is player:
                    model.ball.owner = None
                    model.ball.velocity = [0.0, 0.0]
                    model.last_owner = None
            for index, spec in enumerate(draft.to_specs()):
                home = cfg.resolve_position(team_key, spec.position)
                speed = spec.speed if spec.speed is not None else 2.0
                attributes = spec.attributes
                if team_key == "Blue":
                    attributes = _scaled_attributes(
                        attributes,
                        DIFFICULTY_ATTRIBUTE.get(self.settings.difficulty, 1.0),
                    )
                player = PlayerAgent(
                    model,
                    team=team_key,
                    role=spec.role,
                    slot=index,
                    home_pos=home,
                    speed=speed,
                    attributes=attributes,
                    name=spec.name,
                    number=spec.number,
                    player_id=spec.player_id,
                    positions=spec.positions,
                )
                player.on_reset()
                model.space.place_agent(player, home)
                model.players.append(player)
                model.team_players[team_key].append(player)
            if team_key == "Red":
                self.settings.home_lineup = draft
            else:
                self.settings.away_lineup = draft
            self.subs_used[team_key] += len(incoming)
            self.subbed_out[team_key].update(outgoing)
        self.pending_lineups.clear()
        model.team_plans = []
        model._team_cache_tick = -1
        model._pressing_cache = {}
        model._role_pos_cache = None

    def current_agent(self, team_key: str, player_id: str) -> PlayerAgent | None:
        for player in self.model.team_players.get(team_key, []):
            if getattr(player, "player_id", "") == player_id:
                return player
        return None

    def available_bench(self, team_key: str) -> list[PlayerData]:
        lineup = self.settings.home_lineup if team_key == "Red" else self.settings.away_lineup
        blocked = self.subbed_out[team_key]
        return [player for player in lineup.bench if player.player_id not in blocked]

    def substitute(self, team_key: str, out_id: str, in_id: str) -> str | None:
        if self.state not in (STATE_PAUSED, STATE_HALFTIME):
            return "Substitutions are only available at half time or when paused."
        if self.subs_used[team_key] >= 5:
            return "No substitutions remaining."
        lineup = self.settings.home_lineup if team_key == "Red" else self.settings.away_lineup
        if out_id not in lineup.starter_ids:
            return "The outgoing player is not on the pitch."
        if in_id in lineup.starter_ids or in_id in self.subbed_out[team_key]:
            return "The incoming player is not available."
        incoming = lineup.team.player(in_id)
        if incoming.player_id not in {player.player_id for player in lineup.bench}:
            return "The incoming player is not on the bench."
        slot_index = lineup.starter_ids.index(out_id)
        slot = lineup.slots[slot_index]
        outgoing = self.current_agent(team_key, out_id)
        if outgoing is None:
            return "The outgoing player could not be found."
        home = self.model.cfg.resolve_position(team_key, lineup.slot_position(slot_index))
        attributes = incoming.attributes
        if team_key == "Blue":
            attributes = _scaled_attributes(
                attributes, DIFFICULTY_ATTRIBUTE.get(self.settings.difficulty, 1.0)
            )
        new_agent = PlayerAgent(
            self.model,
            team=team_key,
            role=slot.role,
            slot=slot_index,
            home_pos=home,
            speed=incoming.speed,
            attributes=attributes,
            name=incoming.name,
            number=incoming.number,
            player_id=incoming.player_id,
            positions=incoming.positions,
        )
        new_agent.on_reset()
        self.model.replace_agent(outgoing, new_agent)
        lineup.starter_ids[slot_index] = in_id
        self.subbed_out[team_key].add(out_id)
        self.subs_used[team_key] += 1
        return None


__all__ = [
    "Celebration",
    "DIFFICULTIES",
    "FIELD_PRESETS",
    "MatchSession",
    "MatchSettings",
    "STATE_CELEBRATION",
    "STATE_FULLTIME",
    "STATE_HALFTIME",
    "STATE_PAUSED",
    "STATE_PLAYING",
    "STATE_PRE_KICKOFF",
]
