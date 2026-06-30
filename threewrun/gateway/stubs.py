"""Stub connectors (Feature 1). Each raises NotImplementedError with a docstring
explaining how to implement it. They share the same Connector contract as the
working CLI and Telegram connectors, so wiring one up is purely additive.
"""
from __future__ import annotations

from .base import Connector


class SlackConnector(Connector):
    """Slack surface.

    To implement: use slack_bolt's SocketModeHandler. Subscribe to message
    events, forward text to on_message with chat_id=channel, and call
    `client.chat_postMessage(channel=chat_id, text=reply)` in send().
    """

    name = "slack"

    def start(self) -> None:
        raise NotImplementedError("See class docstring for the slack_bolt recipe.")

    def send(self, chat_id: str, text: str) -> None:
        raise NotImplementedError


class WhatsAppConnector(Connector):
    """WhatsApp surface (Meta Cloud API or Twilio).

    To implement: run a webhook receiver (FastAPI/Flask), verify the signature,
    forward inbound message text to on_message with chat_id=sender phone, and
    POST to the Cloud API /messages endpoint in send().
    """

    name = "whatsapp"

    def start(self) -> None:
        raise NotImplementedError("See class docstring for the Cloud API recipe.")

    def send(self, chat_id: str, text: str) -> None:
        raise NotImplementedError


class SignalConnector(Connector):
    """Signal surface (signal-cli).

    To implement: run signal-cli in JSON-RPC daemon mode, poll/subscribe for
    incoming messages, forward to on_message with chat_id=source number, and
    invoke signal-cli `send` in send().
    """

    name = "signal"

    def start(self) -> None:
        raise NotImplementedError("See class docstring for the signal-cli recipe.")

    def send(self, chat_id: str, text: str) -> None:
        raise NotImplementedError


class EmailConnector(Connector):
    """Email surface (IMAP in, SMTP out).

    To implement: poll an IMAP inbox for unread mail, forward the body to
    on_message with chat_id=sender address, and send the reply via smtplib in
    send(). Track processed UIDs to avoid reprocessing.
    """

    name = "email"

    def start(self) -> None:
        raise NotImplementedError("See class docstring for the IMAP/SMTP recipe.")

    def send(self, chat_id: str, text: str) -> None:
        raise NotImplementedError
