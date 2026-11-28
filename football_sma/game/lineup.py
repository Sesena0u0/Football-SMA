"""Line-ups, benches and pre-match formation management."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import PlayerSpec
from .formations import Slot, default_formation, formations_for
from .teams import PlayerData, TeamData


def compat_bonus(player: PlayerData, role: str) -> int:
    if role in player.positions:
        return 8
    adjacent = {
        "GK": {"DEF"},
        "DEF": {"MID", "GK"},
        "MID": {"DEF", "FWD"},
        "FWD": {"MID"},
    }
    if any(position in adjacent.get(role, set()) for position in player.positions):
        return 0
    return -8


def compatibility(player: PlayerData, role: str) -> str:
    if role in player.positions:
        return "natural"
    adjacent = {
        "GK": {"DEF"},
        "DEF": {"MID", "GK"},
        "MID": {"DEF", "FWD"},
        "FWD": {"MID"},
    }
    if any(position in adjacent.get(role, set()) for position in player.positions):
        return "ok"
    return "poor"


@dataclass
class Lineup:
    team: TeamData
    players_per_team: int
    formation_name: str
    starter_ids: list[str] = field(default_factory=list)
    positions: dict[int, tuple[float, float]] = field(default_factory=dict)

    @property
    def slots(self) -> list[Slot]:
        return formations_for(self.players_per_team)[self.formation_name]

    @property
    def starters(self) -> list[PlayerData]:
        return [self.team.player(player_id) for player_id in self.starter_ids]

    @property
    def bench(self) -> list[PlayerData]:
        starters = set(self.starter_ids)
        return [player for player in self.team.players if player.player_id not in starters]

    @property
    def overall(self) -> int:
        starters = self.starters
        return int(round(sum(player.overall for player in starters) / max(1, len(starters))))

    def slot_position(self, index: int) -> tuple[float, float]:
        if index in self.positions:
            return self.positions[index]
        slot = self.slots[index]
        return (slot.x, slot.y)

    def set_slot_position(self, index: int, x: float, y: float) -> None:
        if 0 <= index < len(self.slots):
            self.positions[index] = (
                max(0.02, min(0.98, x)),
                max(0.05, min(0.95, y)),
            )

    def slot_player(self, index: int) -> PlayerData | None:
        if 0 <= index < len(self.starter_ids):
            return self.team.player(self.starter_ids[index])
        return None

    def assign(self, slot_index: int, player_id: str) -> None:
        if not (0 <= slot_index < len(self.slots)):
            return
        if player_id in self.starter_ids:
            old_index = self.starter_ids.index(player_id)
            self.starter_ids[old_index] = self.starter_ids[slot_index]
        self.starter_ids[slot_index] = player_id

    def swap_players(self, first_id: str, second_id: str) -> None:
        first_slot = self.starter_ids.index(first_id) if first_id in self.starter_ids else None
        second_slot = self.starter_ids.index(second_id) if second_id in self.starter_ids else None
        if first_slot is not None and second_slot is not None:
            self.starter_ids[first_slot], self.starter_ids[second_slot] = (
                self.starter_ids[second_slot],
                self.starter_ids[first_slot],
            )
            return
        if first_slot is not None:
            self.starter_ids[first_slot] = second_id
            return
        if second_slot is not None:
            self.starter_ids[second_slot] = first_id

    def set_formation(self, name: str) -> None:
        slots = formations_for(self.players_per_team)
        if name not in slots:
            raise ValueError(f"unknown formation {name}")
        self.formation_name = name
        self.positions.clear()

    def auto(self) -> None:
        self.starter_ids = auto_starters(
            self.team, self.players_per_team, self.formation_name
        )

    def warnings(self) -> list[str]:
        messages: list[str] = []
        used: set[str] = set()
        for player_id in self.starter_ids:
            if player_id in used:
                messages.append("A player is selected twice.")
            used.add(player_id)
        if len(self.starter_ids) != self.players_per_team:
            messages.append("Starting lineup is incomplete.")
        for index, slot in enumerate(self.slots):
            player = self.slot_player(index)
            if player is None:
                continue
            if slot.role == "GK" and "GK" not in player.positions:
                messages.append(f"{player.name} is not a goalkeeper.")
            if compatibility(player, slot.role) == "poor":
                messages.append(f"{player.name} is out of position ({slot.role}).")
        return messages

    def to_specs(self) -> list[PlayerSpec]:
        specs: list[PlayerSpec] = []
        for index, (slot, player) in enumerate(zip(self.slots, self.starters)):
            x, y = self.slot_position(index)
            specs.append(
                PlayerSpec(
                    role=slot.role,
                    position=(x, y),
                    speed=player.speed,
                    attributes=player.attributes,
                    name=player.name,
                    number=player.number,
                    player_id=player.player_id,
                    positions=player.positions,
                )
            )
        return specs


def auto_starters(team: TeamData, players_per_team: int, formation_name: str) -> list[str]:
    slots = formations_for(players_per_team)[formation_name]
    available = list(team.players)
    selected: set[str] = set()
    ordered: list[str] = [""] * players_per_team
    # Goalkeeper first, then the rest by role importance.
    order = sorted(
        range(len(slots)),
        key=lambda index: 0 if slots[index].role == "GK" else 1,
    )
    for index in order:
        slot = slots[index]
        candidates = [player for player in available if player.player_id not in selected]
        if slot.role == "GK":
            keepers = [player for player in candidates if "GK" in player.positions]
            candidates = keepers or candidates
        if not candidates:
            break
        best = max(
            candidates,
            key=lambda player: (
                player.rating_for(slot.role) + compat_bonus(player, slot.role),
                player.overall,
            ),
        )
        ordered[index] = best.player_id
        selected.add(best.player_id)
    # Fill missing slots with any remaining player.
    for index, player_id in enumerate(ordered):
        if player_id:
            continue
        remaining = [player.player_id for player in available if player.player_id not in selected]
        if not remaining:
            break
        ordered[index] = remaining[0]
        selected.add(remaining[0])
    return ordered


def new_lineup(
    team: TeamData,
    players_per_team: int,
    formation_name: str | None = None,
) -> Lineup:
    name = default_formation(
        players_per_team,
        formation_name or team.default_formation,
    )
    lineup = Lineup(team, players_per_team, name)
    lineup.auto()
    return lineup


__all__ = [
    "Lineup",
    "auto_starters",
    "compatibility",
    "compat_bonus",
    "new_lineup",
]
