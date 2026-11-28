"""Game data: ten fictional clubs loaded from ``teams/*.json``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..attributes import ATTRIBUTE_DEFAULTS, PlayerAttributes

from ..resources import resource_path

TEAMS_DIR = resource_path("teams")

ROLE_WEIGHTS: dict[str, dict[str, float]] = {
    "GK": {
        "reflexes": 0.26,
        "handling": 0.22,
        "diving": 0.18,
        "gk_positioning": 0.24,
        "kicking": 0.10,
    },
    "DEF": {
        "defensive_awareness": 0.20,
        "tackling": 0.18,
        "marking": 0.17,
        "interception": 0.13,
        "strength": 0.12,
        "pace": 0.10,
        "balance": 0.05,
        "decisions": 0.05,
    },
    "MID": {
        "short_passing": 0.16,
        "vision": 0.13,
        "technique": 0.12,
        "ball_control": 0.11,
        "first_touch": 0.09,
        "stamina": 0.09,
        "work_rate": 0.08,
        "decisions": 0.06,
        "long_passing": 0.06,
        "dribbling": 0.05,
        "composure": 0.05,
    },
    "FWD": {
        "finishing": 0.22,
        "shot_power": 0.15,
        "off_ball": 0.14,
        "pace": 0.13,
        "composure": 0.10,
        "dribbling": 0.09,
        "first_touch": 0.07,
        "acceleration": 0.06,
        "technique": 0.04,
    },
}


def role_rating(attributes: PlayerAttributes, role: str) -> int:
    weights = ROLE_WEIGHTS[role]
    total = sum(attributes.get(key) * weight for key, weight in weights.items())
    return int(round(total / sum(weights.values())))


@dataclass(frozen=True)
class PlayerData:
    player_id: str
    name: str
    number: int
    positions: tuple[str, ...]
    attributes: PlayerAttributes
    team_id: str

    @property
    def primary_role(self) -> str:
        return self.positions[0] if self.positions else "MID"

    @property
    def overall(self) -> int:
        return role_rating(self.attributes, self.primary_role)

    @property
    def speed(self) -> float:
        return 0.9 + self.attributes.pace * 0.024

    def rating_for(self, role: str) -> int:
        rating = role_rating(self.attributes, role)
        if role == self.primary_role or role in self.positions:
            return rating
        adjacent = {
            "GK": {"DEF"},
            "DEF": {"MID", "GK"},
            "MID": {"DEF", "FWD"},
            "FWD": {"MID"},
        }
        if any(position in adjacent.get(role, set()) for position in self.positions):
            return max(1, rating - 5)
        return max(1, rating - 12)


def _hex(value: str) -> tuple[int, int, int]:
    text = str(value).strip().lstrip("#")
    if len(text) != 6:
        raise ValueError(f"invalid colour {value!r}")
    return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4))


@dataclass(frozen=True)
class TeamData:
    team_id: str
    name: str
    short_name: str
    city: str
    stadium: str
    tier: str
    colors: dict[str, str]
    kit: dict[str, Any]
    default_formation: str
    style: str
    players: tuple[PlayerData, ...]

    @property
    def primary_color(self) -> tuple[int, int, int]:
        return _hex(self.colors.get("primary", "#2D6CDF"))

    @property
    def secondary_color(self) -> tuple[int, int, int]:
        return _hex(self.colors.get("secondary", "#0E2A3A"))

    @property
    def accent_color(self) -> tuple[int, int, int]:
        return _hex(self.colors.get("accent", "#F0A020"))

    @property
    def keeper_color(self) -> tuple[int, int, int]:
        return _hex(self.colors.get("keeper", "#F5D547"))

    @property
    def shirt_colors(self) -> tuple[str, ...]:
        shirt = self.kit.get("shirt") or []
        if isinstance(shirt, list) and len(shirt) >= 3:
            return tuple(str(color) for color in shirt[:3])
        primary = self.colors.get("primary", "#2D6CDF")
        return (primary, primary, primary)

    def players_by_role(self, role: str) -> list[PlayerData]:
        return [player for player in self.players if role in player.positions]

    @property
    def overall(self) -> int:
        best = sorted((player.overall for player in self.players), reverse=True)[:11]
        return int(round(sum(best) / max(1, len(best))))

    @property
    def attack(self) -> int:
        values = sorted(
            (player.rating_for("FWD") for player in self.players if "FWD" in player.positions),
            reverse=True,
        )[:4]
        return int(round(sum(values) / max(1, len(values))))

    @property
    def midfield(self) -> int:
        values = sorted(
            (player.rating_for("MID") for player in self.players if "MID" in player.positions),
            reverse=True,
        )[:5]
        return int(round(sum(values) / max(1, len(values))))

    @property
    def defence(self) -> int:
        values = sorted(
            (
                player.rating_for("DEF")
                for player in self.players
                if "DEF" in player.positions or "GK" in player.positions
            ),
            reverse=True,
        )[:5]
        return int(round(sum(values) / max(1, len(values))))

    def player(self, player_id: str) -> PlayerData:
        for player in self.players:
            if player.player_id == player_id:
                return player
        raise KeyError(player_id)


def load_team(path: Path) -> TeamData:
    data = json.loads(path.read_text(encoding="utf-8"))
    team_id = str(data.get("id") or path.stem)
    players_raw = data.get("players")
    if not isinstance(players_raw, list):
        raise ValueError(f"{path}: players must be a list")
    players: list[PlayerData] = []
    seen_ids: set[str] = set()
    seen_numbers: set[int] = set()
    for index, entry in enumerate(players_raw):
        player_id = str(entry.get("id") or f"{team_id}-{index + 1:02d}")
        if player_id in seen_ids:
            raise ValueError(f"{path}: duplicate player id {player_id}")
        seen_ids.add(player_id)
        number = int(entry.get("number", index + 1))
        if number in seen_numbers:
            raise ValueError(f"{path}: duplicate shirt number {number}")
        seen_numbers.add(number)
        positions = entry.get("positions") or [entry.get("role", "MID")]
        positions = tuple(str(position) for position in positions)
        if not positions:
            raise ValueError(f"{path}: player {player_id} has no position")
        for position in positions:
            if position not in ROLE_WEIGHTS:
                raise ValueError(f"{path}: invalid position {position!r}")
        attributes = PlayerAttributes.from_dict(entry.get("attributes"))
        players.append(
            PlayerData(
                player_id=player_id,
                name=str(entry.get("name") or player_id),
                number=number,
                positions=positions,
                attributes=attributes,
                team_id=team_id,
            )
        )
    if players_raw and len(players) != 15:
        raise ValueError(f"{path}: expected 15 players, got {len(players)}")
    if not any("GK" in player.positions for player in players):
        raise ValueError(f"{path}: no goalkeeper")
    return TeamData(
        team_id=team_id,
        name=str(data.get("name") or team_id.title()),
        short_name=str(data.get("short_name") or team_id[:3].upper()),
        city=str(data.get("city") or ""),
        stadium=str(data.get("stadium") or ""),
        tier=str(data.get("tier") or "mid"),
        colors={key: str(value) for key, value in (data.get("colors") or {}).items()},
        kit=dict(data.get("kit") or {}),
        default_formation=str(data.get("default_formation") or "4-3-3"),
        style=str(data.get("style") or ""),
        players=tuple(players),
    )


def load_teams(directory: Path | None = None) -> list[TeamData]:
    root = Path(directory) if directory is not None else TEAMS_DIR
    teams = [load_team(path) for path in sorted(root.glob("*.json"))]
    if not teams:
        raise FileNotFoundError(f"no team found in {root}")
    return teams


def team_by_id(teams: list[TeamData], team_id: str) -> TeamData:
    for team in teams:
        if team.team_id == team_id:
            return team
    raise KeyError(team_id)


__all__ = [
    "ATTRIBUTE_DEFAULTS",
    "PlayerAttributes",
    "PlayerData",
    "TeamData",
    "TEAMS_DIR",
    "load_team",
    "load_teams",
    "role_rating",
    "team_by_id",
]
