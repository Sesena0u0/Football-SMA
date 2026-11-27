"""Messages inter-agents (TP4).

Les messages sont déposés dans un bus et livrés au tick suivant : cela évite que
l'ordre d'appel des agents (mélangé à chaque tick) ne change le résultat.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .agents import PlayerAgent


INFORM = "INFORM"
REQUEST = "REQUEST"
PROPOSE = "PROPOSE"
CONFIRM = "CONFIRM"

PERFORMATIVES = (INFORM, REQUEST, PROPOSE, CONFIRM)


@dataclass
class Message:
    sender_id: int
    receiver_id: int | None
    performative: str
    content: str
    payload: dict[str, Any] = field(default_factory=dict)
    tick: int = 0

    def __post_init__(self) -> None:
        if self.performative not in PERFORMATIVES:
            raise ValueError(f"performatif inconnu : {self.performative!r}")


class MessageBus:
    """Boîte aux lettres différée (livraison au tick suivant)."""

    def __init__(self) -> None:
        self.pending: list[Message] = []
        self.sent = 0
        self.delivered = 0

    def send(self, message: Message) -> None:
        self.pending.append(message)
        self.sent += 1

    def deliver(self, players: list["PlayerAgent"]) -> int:
        """Distribue les messages en attente. Retourne le nombre de livraisons."""
        if not self.pending:
            return 0
        by_id = {player.unique_id: player for player in players}
        count = 0
        for message in self.pending:
            sender = by_id.get(message.sender_id)
            if message.receiver_id is None:
                targets = [
                    player
                    for player in players
                    if sender is not None
                    and player is not sender
                    and player.team == sender.team
                ]
            else:
                receiver = by_id.get(message.receiver_id)
                targets = [receiver] if receiver is not None else []
            for target in targets:
                target.inbox.append(message)
                count += 1
        self.pending.clear()
        self.delivered += count
        return count

    def clear(self) -> None:
        self.pending.clear()
