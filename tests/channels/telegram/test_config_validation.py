# -*- coding: utf-8 -*-
import pytest
from pydantic import ValidationError

from copaw.config.config import TelegramConfig


def test_open_policy_requires_wildcard_allow_from():
    with pytest.raises(ValidationError):
        TelegramConfig.model_validate(
            {
                "enabled": True,
                "dm_policy": "open",
                "allow_from": ["1001"],
            }
        )


def test_webhook_requires_secret():
    with pytest.raises(ValidationError):
        TelegramConfig.model_validate(
            {
                "enabled": True,
                "webhook_url": "https://example.com/api/telegram/webhook/default",
                "webhook_secret": "",
            }
        )


def test_account_webhook_requires_secret():
    with pytest.raises(ValidationError):
        TelegramConfig.model_validate(
            {
                "enabled": True,
                "accounts": {
                    "ops": {
                        "webhook_url": "https://example.com/api/telegram/webhook/ops",
                        "webhook_secret": "",
                    }
                },
            }
        )


def test_duplicate_account_tokens_rejected():
    with pytest.raises(ValidationError):
        TelegramConfig.model_validate(
            {
                "enabled": True,
                "default_account": "default",
                "accounts": {
                    "a": {"bot_token": "111:AAA"},
                    "b": {"bot_token": "111:AAA"},
                },
            }
        )


def test_open_policy_with_wildcard_is_valid():
    cfg = TelegramConfig.model_validate(
        {
            "enabled": True,
            "dm_policy": "open",
            "allow_from": ["*"],
            "accounts": {
                "ops": {
                    "dm_policy": "open",
                    "allow_from": ["*"],
                }
            },
        }
    )
    assert cfg.dm_policy == "open"
    assert cfg.allow_from == ["*"]
