# -*- coding: utf-8 -*-
import asyncio

from agentscope_runtime.engine.schemas.agent_schemas import ContentType, TextContent

from copaw.app.channels.telegram.channel import TelegramChannel


async def _dummy_process(_request):
    if False:  # pragma: no cover
        yield None


def _make_channel():
    return TelegramChannel(
        process=_dummy_process,
        enabled=True,
        bot_prefix="[BOT] ",
        bot_token="",
        token_file="",
        default_account="default",
    )


def test_resolve_session_id_dm_group_topic():
    ch = _make_channel()
    dm = ch.resolve_session_id(
        "1001",
        {
            "account_id": "default",
            "chat_id": "1001",
            "chat_type": "private",
            "thread_id": None,
        },
    )
    grp = ch.resolve_session_id(
        "1001",
        {
            "account_id": "ops",
            "chat_id": "-10001",
            "chat_type": "supergroup",
            "thread_id": None,
        },
    )
    topic = ch.resolve_session_id(
        "1001",
        {
            "account_id": "ops",
            "chat_id": "-10001",
            "chat_type": "supergroup",
            "thread_id": 12,
        },
    )

    assert dm == "telegram:acct:default:dm:1001"
    assert grp == "telegram:acct:ops:grp:-10001"
    assert topic == "telegram:acct:ops:grp:-10001:topic:12"


def test_build_agent_request_from_native():
    ch = _make_channel()
    req = ch.build_agent_request_from_native(
        {
            "channel_id": "telegram",
            "sender_id": "1001",
            "content_parts": [TextContent(type=ContentType.TEXT, text="hi")],
            "meta": {
                "account_id": "default",
                "chat_id": "1001",
                "chat_type": "private",
                "thread_id": None,
                "user_id": "1001",
            },
        }
    )
    assert req.channel == "telegram"
    assert req.user_id == "1001"
    assert req.session_id == "telegram:acct:default:dm:1001"


def test_to_handle_from_target_and_parse_back():
    ch = _make_channel()
    to_handle = ch.to_handle_from_target(
        user_id="1001",
        session_id="telegram:acct:ops:grp:-10001:topic:12",
    )
    assert to_handle == "telegram:acct:ops:grp:-10001:topic:12"
    route = ch._route_from_handle(to_handle)  # pylint: disable=protected-access
    assert route["account_id"] == "ops"
    assert route["chat_id"] == "-10001"
    assert route["thread_id"] == 12


def test_get_debounce_key_prefers_session_id():
    ch = _make_channel()
    key = ch.get_debounce_key(
        {
            "session_id": "telegram:acct:ops:grp:-10001:topic:12",
            "meta": {"chat_id": "-10001", "thread_id": 12},
        }
    )
    assert key == "telegram:acct:ops:grp:-10001:topic:12"


def test_build_inline_reply_markup():
    ch = _make_channel()
    markup = ch._build_inline_reply_markup(  # pylint: disable=protected-access
        [
            [
                {"text": "Approve", "callback_data": "approve:123"},
                {"text": "Open", "url": "https://example.com"},
            ]
        ]
    )
    assert markup is not None
    assert markup["inline_keyboard"][0][0]["callback_data"] == "approve:123"
    assert markup["inline_keyboard"][0][1]["url"] == "https://example.com"
