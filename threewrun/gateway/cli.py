"""CLI connector (Feature 1) — a fully working interactive REPL."""
from __future__ import annotations

import sys

from .base import Connector


class CLIConnector(Connector):
    name = "cli"

    def __init__(self, on_message):
        super().__init__(on_message)
        self.chat_id = "local"

    def send(self, chat_id: str, text: str) -> None:
        # The scheduler delivers to this surface too; just print to stdout.
        print(f"\n3wrun> {text}\n")

    def start(self) -> None:
        print("3wrun CLI — type a message, or /quit to exit.\n")
        while True:
            try:
                line = input("you> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            if line in ("/quit", "/exit"):
                break
            reply = self.on_message(self.name, self.chat_id, line)
            self.send(self.chat_id, reply)
        sys.stdout.flush()
