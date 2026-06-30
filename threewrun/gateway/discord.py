"""Discord connector (Feature 1) via discord.py.

Channels are addressed by name (not numeric ID) so routing in cli.py can map
e.g. "#scan-leads" to the scan-leads skill. If DISCORD_BOT_TOKEN is unset,
the connector logs "disabled" and start() returns immediately, same as the
Telegram connector's pattern.
"""
from __future__ import annotations

import asyncio

from .. import config
from .base import Connector

_MAX_LEN = 2000  # Discord message length limit


def _chunks(text: str, size: int = _MAX_LEN):
    for i in range(0, len(text), size):
        yield text[i : i + size]


class DiscordConnector(Connector):
    name = "discord"

    def __init__(self, on_message, token: str | None = None):
        super().__init__(on_message)
        self.token = token or config.discord_token()
        self._client = None
        self._loop = None
        self._channel_ids: dict[str, int] = {}  # channel name -> id, learned on use

    def start(self) -> None:
        if not self.token:
            print("[discord] disabled (set DISCORD_BOT_TOKEN to enable)")
            return

        try:
            import discord
        except ImportError:
            print("[discord] disabled (pip install discord.py>=2.4 to enable)")
            return

        intents = discord.Intents.default()
        intents.message_content = True
        client = discord.Client(intents=intents)
        self._client = client

        @client.event
        async def on_ready():
            print(f"[discord] logged in as {client.user}")

        @client.event
        async def on_message(message):
            if message.author == client.user or not message.content:
                return
            chat_id = getattr(message.channel, "name", None) or str(message.channel.id)
            self._channel_ids[chat_id] = message.channel.id
            reply = self.on_message(self.name, chat_id, message.content)
            for chunk in _chunks(reply or ""):
                await message.channel.send(chunk)

        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        print("[discord] connecting")
        self._loop.run_until_complete(client.start(self.token))

    def _resolve_channel_id(self, name: str) -> int | None:
        """Look up a channel by name across all guilds the bot is in, beyond
        what's been learned from inbound messages (so send() works even to a
        channel that's never sent us anything, e.g. a fresh #main)."""
        for guild in self._client.guilds:
            for ch in guild.text_channels:
                if ch.name == name:
                    self._channel_ids[name] = ch.id
                    return ch.id
        return None

    def send(self, chat_id: str, text: str) -> None:
        if not self._client or not self._loop or not text:
            return
        channel_id = self._channel_ids.get(chat_id)
        if channel_id is None:
            try:
                channel_id = int(chat_id)
            except ValueError:
                channel_id = self._resolve_channel_id(chat_id)
        if channel_id is None:
            print(f"[discord] send failed: unknown channel '{chat_id}'")
            return
        channel = self._client.get_channel(channel_id)
        if channel is None:
            print(f"[discord] send failed: channel '{chat_id}' not in cache")
            return
        for chunk in _chunks(text):
            asyncio.run_coroutine_threadsafe(channel.send(chunk), self._loop)
