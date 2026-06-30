"""Gateway: one process, many connectors, one shared agent core (Feature 1).

The gateway gives every connector the same `on_message` callback, which routes
into the shared Agent. Because all surfaces share one MemoryStore, memory is
shared across them. The CLI connector runs in the foreground; others run in
background threads.
"""
from __future__ import annotations

import threading

from .cli import CLIConnector
from .discord import DiscordConnector
from .telegram import TelegramConnector
from .stubs import (
    EmailConnector,
    SignalConnector,
    SlackConnector,
    WhatsAppConnector,
)


class Gateway:
    def __init__(self, agent):
        self.agent = agent
        self.connectors: dict = {}

    def on_message(self, surface: str, chat_id: str, text: str) -> str:
        return self.agent.run(text, surface=surface, chat_id=chat_id)

    def register(self, connector) -> None:
        self.connectors[connector.name] = connector

    def default_connectors(self) -> None:
        """Register the working connectors. Stubs are available but not started."""
        self.register(CLIConnector(self.on_message))
        self.register(TelegramConnector(self.on_message))
        self.register(DiscordConnector(self.on_message))

    def start_background(self) -> None:
        """Start every non-CLI connector in its own daemon thread."""
        for name, conn in self.connectors.items():
            if name == "cli":
                continue
            threading.Thread(target=conn.start, daemon=True).start()

    def run_cli(self) -> None:
        self.connectors["cli"].start()
