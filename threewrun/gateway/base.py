"""Connector base class (Feature 1).

A Connector bridges one chat surface to the shared agent core. The gateway gives
each connector an inbound-message callback `on_message(surface, chat_id, text)`
that returns the agent's reply; the connector delivers that reply via `send`.
"""
from __future__ import annotations

from typing import Callable

# on_message(surface, chat_id, text) -> reply_text
InboundCallback = Callable[[str, str, str], str]


class Connector:
    #: stable surface name used as the memory partition key
    name: str = "base"

    def __init__(self, on_message: InboundCallback):
        self.on_message = on_message

    def start(self) -> None:
        """Begin receiving messages (blocking or spawns its own thread)."""
        raise NotImplementedError

    def send(self, chat_id: str, text: str) -> None:
        """Deliver an outbound message to a chat on this surface."""
        raise NotImplementedError
