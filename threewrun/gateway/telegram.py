"""Telegram connector (Feature 1) via raw Bot API long-polling.

Uses urllib (stdlib) so no extra dependency is required. If TELEGRAM_BOT_TOKEN
is unset, the connector logs "disabled" and start() returns immediately.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from .. import config
from .base import Connector

_API = "https://api.telegram.org/bot{token}/{method}"


class TelegramConnector(Connector):
    name = "telegram"

    def __init__(self, on_message, token: str | None = None):
        super().__init__(on_message)
        self.token = token or config.telegram_token()
        self._offset = 0

    def _call(self, method: str, params: dict) -> dict:
        url = _API.format(token=self.token, method=method)
        data = urllib.parse.urlencode(params).encode()
        with urllib.request.urlopen(url, data=data, timeout=65) as r:
            return json.loads(r.read().decode())

    def send(self, chat_id: str, text: str) -> None:
        if not self.token:
            return
        try:
            self._call("sendMessage", {"chat_id": chat_id, "text": text})
        except Exception as e:  # never let a delivery error kill the loop
            print(f"[telegram] send failed: {e}")

    def start(self) -> None:
        if not self.token:
            print("[telegram] disabled (set TELEGRAM_BOT_TOKEN to enable)")
            return
        print("[telegram] long-polling started")
        while True:
            try:
                resp = self._call(
                    "getUpdates", {"offset": self._offset, "timeout": 60}
                )
            except Exception as e:
                print(f"[telegram] poll error: {e}; retrying")
                time.sleep(3)
                continue
            for upd in resp.get("result", []):
                self._offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                text = msg.get("text")
                chat_id = str((msg.get("chat") or {}).get("id", ""))
                if text and chat_id:
                    reply = self.on_message(self.name, chat_id, text)
                    self.send(chat_id, reply)
