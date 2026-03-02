# -*- coding: utf-8 -*-
"""Telegram API: pairing management, account status, webhook ingress."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Body, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from ..channels.telegram import TelegramChannel


router = APIRouter(prefix="/telegram", tags=["telegram"])


class PairingApproveBody(BaseModel):
    code: str = Field(..., description="Pairing code issued to DM sender")
    account_id: Optional[str] = Field(
        default=None,
        description="Optional Telegram account id",
    )


class PairingRejectBody(BaseModel):
    code: str = Field(..., description="Pairing code issued to DM sender")
    account_id: Optional[str] = Field(
        default=None,
        description="Optional Telegram account id",
    )


async def _get_telegram_channel(request: Request) -> TelegramChannel:
    channel_manager = getattr(request.app.state, "channel_manager", None)
    if channel_manager is None:
        raise HTTPException(
            status_code=503,
            detail="channel manager not ready",
        )

    ch = await channel_manager.get_channel("telegram")
    if ch is None:
        raise HTTPException(
            status_code=404,
            detail="telegram channel is not configured",
        )
    if not isinstance(ch, TelegramChannel):
        raise HTTPException(
            status_code=500,
            detail="configured telegram channel has unexpected type",
        )
    return ch


@router.get(
    "/pairing/pending",
    summary="List pending Telegram pairing requests",
)
async def list_pending_pairings(
    request: Request,
    account_id: Optional[str] = Query(None, description="Optional account id"),
) -> dict[str, Any]:
    telegram = await _get_telegram_channel(request)
    return {
        "items": telegram.list_pending_pairings(account_id=account_id),
        "account_id": account_id,
    }


@router.post(
    "/pairing/approve",
    summary="Approve a Telegram pairing request",
)
async def approve_pairing(
    request: Request,
    payload: PairingApproveBody = Body(...),
) -> dict[str, Any]:
    telegram = await _get_telegram_channel(request)
    approved = await telegram.approve_pairing(
        code=payload.code,
        account_id=payload.account_id,
    )
    if approved is None:
        raise HTTPException(status_code=404, detail="pairing code not found")
    return {"ok": True, "item": approved}


@router.post(
    "/pairing/reject",
    summary="Reject a Telegram pairing request",
)
async def reject_pairing(
    request: Request,
    payload: PairingRejectBody = Body(...),
) -> dict[str, Any]:
    telegram = await _get_telegram_channel(request)
    rejected = telegram.reject_pairing(
        code=payload.code,
        account_id=payload.account_id,
    )
    if rejected is None:
        raise HTTPException(status_code=404, detail="pairing code not found")
    return {"ok": True, "item": rejected}


@router.get(
    "/accounts/status",
    summary="List Telegram account runtime status",
)
async def list_account_status(request: Request) -> dict[str, Any]:
    telegram = await _get_telegram_channel(request)
    return {"items": telegram.list_account_status()}


@router.post(
    "/webhook/{account_id}",
    summary="Telegram webhook ingress",
)
async def telegram_webhook(
    account_id: str,
    request: Request,
    x_telegram_bot_api_secret_token: str = Header(
        default="",
        alias="X-Telegram-Bot-Api-Secret-Token",
    ),
) -> dict[str, Any]:
    telegram = await _get_telegram_channel(request)
    update = await request.json()

    ok, reason = await telegram.handle_webhook(
        account_id=account_id,
        update=update if isinstance(update, dict) else {},
        secret_token=x_telegram_bot_api_secret_token or "",
    )
    if ok:
        return {"ok": True}

    if reason == "invalid_secret":
        raise HTTPException(status_code=401, detail=reason)
    raise HTTPException(status_code=400, detail=reason)
