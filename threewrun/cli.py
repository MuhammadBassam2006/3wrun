"""3wrun entrypoint. Wires the Anthropic client, memory, agent, gateway, and
scheduler together and launches the interactive CLI (with Telegram + scheduler
in the background)."""
from __future__ import annotations

import os
import sys
import time

from . import config
from .core.agent import Agent
from .gateway.gateway import Gateway
from .memory.store import MemoryStore
from .scheduler.nlparse import parse_to_cron
from .scheduler.runner import Scheduler


def build_agent():
    """Construct the shared Agent with a real Anthropic client. Prefers an
    OAuth token (`claude setup-token`, uses a Claude subscription) over a
    metered ANTHROPIC_API_KEY when both are present."""
    import anthropic

    token = config.oauth_token()
    key = config.api_key()
    if token:
        client = anthropic.Anthropic(auth_token=token)
    elif key:
        client = anthropic.Anthropic(api_key=key)
    else:
        print(
            "No credentials set. Either:\n"
            "  CLAUDE_CODE_OAUTH_TOKEN  (from `claude setup-token`, uses your Claude subscription)\n"
            "  ANTHROPIC_API_KEY        (metered API billing)\n"
            "  PowerShell:  $env:CLAUDE_CODE_OAUTH_TOKEN = '...'",
            file=sys.stderr,
        )
        sys.exit(1)
    store = MemoryStore(config.DB_PATH)
    return Agent(client, store), store


# Discord channels that should run as a specific Claude Code skill (see
# D:\3wrun\.claude\skills\<name>\SKILL.md) instead of the general agent. Any
# reply from one of these channels is also echoed to the "main" channel.
DISCORD_SKILL_CHANNELS = {"scan-leads", "enrich-leads"}


def main() -> None:
    config.ensure_dirs()
    agent, store = build_agent()

    gateway = Gateway(agent)
    gateway.default_connectors()

    scheduler = Scheduler(agent, store, gateway.connectors)
    scheduler.start()

    # A tiny in-CLI command for scheduling jobs in natural language.
    cli = gateway.connectors["cli"]

    def on_message(surface, chat_id, text):
        if text.startswith("/schedule "):
            phrase = text[len("/schedule "):]
            cron = parse_to_cron(phrase, agent.client)
            if not cron:
                return "Could not parse that schedule. Try 'every weekday at 9am: <task>'."
            prompt = phrase.split(":", 1)[1].strip() if ":" in phrase else phrase
            scheduler.add_job(prompt, cron, surface, chat_id)
            return f"Scheduled (cron: {cron})."

        extra_system = None
        is_skill_channel = surface == "discord" and chat_id in DISCORD_SKILL_CHANNELS
        if is_skill_channel:
            body = config.load_claude_skill(chat_id)
            if body:
                extra_system = (
                    f"You are operating as the '{chat_id}' agent for this "
                    f"conversation. Follow these instructions:\n\n{body}"
                )

        reply = agent.run(text, surface=surface, chat_id=chat_id, extra_system=extra_system)

        if is_skill_channel and reply:
            discord_conn = gateway.connectors.get("discord")
            if discord_conn:
                discord_conn.send("main", f"**[{chat_id}]** {reply}")
        return reply

    cli.on_message = on_message
    for c in gateway.connectors.values():
        c.on_message = on_message

    gateway.start_background()
    try:
        if os.environ.get("THREEWRUN_DAEMON") == "1":
            # Headless mode: connectors (Discord, Telegram, ...) keep running
            # in their background threads; just block the main thread forever.
            print("3wrun running headless (THREEWRUN_DAEMON=1) — Ctrl+C to stop.")
            while True:
                time.sleep(3600)
        else:
            gateway.run_cli()
    except KeyboardInterrupt:
        pass
    finally:
        scheduler.stop()
        store.close()


if __name__ == "__main__":
    main()
