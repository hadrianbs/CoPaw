# -*- coding: utf-8 -*-
"""CLI pairing management for channel authorization workflows."""
from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

import click

from ..config import load_config
from ..app.channels.telegram import TelegramChannel


def _print_json(payload: Any) -> None:
    click.echo(json.dumps(payload, ensure_ascii=False, indent=2))


async def _noop_process(_request):
    if False:  # pragma: no cover
        yield None


def _load_telegram_channel() -> TelegramChannel:
    config = load_config()
    return TelegramChannel.from_config(
        process=_noop_process,
        config=config.channels.telegram,
    )


@click.group("pairing")
def pairing_group() -> None:
    """Manage channel pairing approvals (currently Telegram)."""


@pairing_group.command("list")
@click.argument("channel", type=click.Choice(["telegram"], case_sensitive=False))
@click.option("--account", "account_id", default=None, help="Telegram account id")
def list_pairings(channel: str, account_id: Optional[str]) -> None:
    """List pending pairing requests for a channel."""
    if channel.lower() != "telegram":
        raise click.ClickException("only telegram pairing is currently supported")

    telegram = _load_telegram_channel()
    items = telegram.list_pending_pairings(account_id=account_id)
    _print_json({"channel": "telegram", "account_id": account_id, "items": items})


@pairing_group.command("approve")
@click.argument("channel", type=click.Choice(["telegram"], case_sensitive=False))
@click.argument("code", type=str)
@click.option("--account", "account_id", default=None, help="Telegram account id")
def approve_pairing(channel: str, code: str, account_id: Optional[str]) -> None:
    """Approve a pairing code for a channel."""
    if channel.lower() != "telegram":
        raise click.ClickException("only telegram pairing is currently supported")

    async def _run() -> Optional[dict]:
        telegram = _load_telegram_channel()
        try:
            return await telegram.approve_pairing(code=code, account_id=account_id)
        finally:
            await telegram.stop()

    result = asyncio.run(_run())
    if result is None:
        raise click.ClickException("pairing code not found or expired")
    _print_json({"ok": True, "item": result})


@pairing_group.command("reject")
@click.argument("channel", type=click.Choice(["telegram"], case_sensitive=False))
@click.argument("code", type=str)
@click.option("--account", "account_id", default=None, help="Telegram account id")
def reject_pairing(channel: str, code: str, account_id: Optional[str]) -> None:
    """Reject a pairing code for a channel."""
    if channel.lower() != "telegram":
        raise click.ClickException("only telegram pairing is currently supported")

    telegram = _load_telegram_channel()
    result = telegram.reject_pairing(code=code, account_id=account_id)
    if result is None:
        raise click.ClickException("pairing code not found or expired")
    _print_json({"ok": True, "item": result})
