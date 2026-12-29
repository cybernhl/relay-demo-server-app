#!/usr/bin/env python3
"""Fake-service mock tests: direct REST + envelope ingress full chain."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DEMO_CLIENT_KEYS"] = "demo-client-1:test-key-1,demo-client-2:test-key-2"

from app.envelope import decrypt_text, encrypt_text  # noqa: E402
from mock_service.fake_service import STORE, dispatch, handle_envelope  # noqa: E402

KEY = "test-key-1"


def call(method, path, body=None, token=None, query=None, headers=None):
    hdrs = list(headers or [])
    if token:
        hdrs.append(("Authorization", f"Bearer {token}"))
    return dispatch(method, path, hdrs, query or {}, body or {})


def envelope_call(inner, client_id="demo-client-1", key=KEY):
    status, env = handle_envelope(
        encrypt_text(key, json.dumps(inner, ensure_ascii=False)), client_id)
    assert status == 200, (status, env)
    return json.loads(decrypt_text(key, env))


def main():
    STORE.reset()
    # config + login wrong/right + me with header token
    status, obj = call("GET", "/api/v1/config/app")
    assert status == 200 and obj["data"]["features"]["dating"], obj
    status, obj = call("POST", "/api/v1/auth/login",
                       {"username": "demo", "password": "wrong"})
    assert status == 401 and obj["error"]["code"] == "invalid_credentials", obj
    status, obj = call("POST", "/api/v1/auth/login",
                       {"username": "demo", "password": "demo-pass-123",
                        "device": {"platform": "android", "app_version": "1.2.0"}})
    assert status == 200, obj
    token, refresh = obj["data"]["access_token"], obj["data"]["refresh_token"]
    status, obj = call("GET", "/api/v1/me")
    assert status == 401 and obj["error"]["code"] == "token_missing", obj
    status, obj = call("GET", "/api/v1/me", token=token)
    assert status == 200 and obj["data"]["coins"] == 1200, obj
    # duplicate Authorization header is a classified error, not a crash
    status, obj = call("GET", "/api/v1/me", headers=[
        ("Authorization", f"Bearer {token}"), ("Authorization", "Bearer x")])
    assert status == 400 and obj["error"]["code"] == "duplicate_header", obj

    # dating: discover pagination, swipe -> match, message, gift
    status, obj = call("GET", "/api/v1/dating/discover", token=token,
                       query={"limit": "2"})
    assert status == 200 and len(obj["data"]["items"]) == 2, obj
    assert obj["data"]["next_cursor"], obj
    status, obj = call("POST", "/api/v1/dating/swipe", token=token,
                       body={"target_id": "u_1001", "action": "like"})
    assert status == 200 and obj["data"]["matched"] is True, obj
    match_id = obj["data"]["match"]["match_id"]
    status, obj = call("POST", f"/api/v1/dating/matches/{match_id}/messages",
                       token=token, body={"text": "嗨 👋"})
    assert status == 201, obj
    status, obj = call("POST", "/api/v1/dating/gifts/send", token=token,
                       body={"target_id": "u_1001", "gift_id": "rose", "qty": 2})
    assert status == 200 and obj["data"]["coins_after"] == 1100, obj
    status, obj = call("POST", "/api/v1/dating/gifts/send", token=token,
                       body={"target_id": "u_1001", "gift_id": "rocket", "qty": 99})
    assert status == 402 and obj["error"]["code"] == "insufficient_coins", obj

    # top-up: idempotent order create, decline, pay, replay no double credit
    order_body = {"pack_id": "coins_m", "channel": "linepay",
                  "idempotency_key": "idem-1"}
    status, obj = call("POST", "/api/v1/game/topup/orders", token=token,
                       body=order_body)
    assert status == 201, obj
    order_id = obj["data"]["order_id"]
    status, obj = call("POST", "/api/v1/game/topup/orders", token=token,
                       body=order_body)
    assert status == 200 and obj["data"]["idempotent_replay"], obj
    status, obj = call("POST", f"/api/v1/game/topup/orders/{order_id}/pay",
                       token=token, body={"method_token": "tok_fake_decline"})
    assert status == 402, obj
    status, obj = call("POST", f"/api/v1/game/topup/orders/{order_id}/pay",
                       token=token, body={"method_token": "tok_fake_ok"})
    assert status == 200 and obj["data"]["coins_after"] == 1100 + 1840, obj
    status, obj = call("POST", f"/api/v1/game/topup/orders/{order_id}/pay",
                       token=token, body={"method_token": "tok_fake_ok"})
    assert status == 200 and obj["data"]["coins_after"] == 1100 + 1840, obj

    # gacha + checkin twice + wallet ledger
    status, obj = call("POST", "/api/v1/game/gacha/draw", token=token,
                       body={"count": 10})
    assert status == 200 and len(obj["data"]["results"]) == 10, obj
    status, obj = call("POST", "/api/v1/game/checkin", token=token)
    assert status == 200, obj
    status, obj = call("POST", "/api/v1/game/checkin", token=token)
    assert status == 409 and obj["error"]["code"] == "already_checked_in", obj
    status, obj = call("GET", "/api/v1/me/wallet", token=token)
    assert status == 200 and obj["data"]["ledger"], obj

    # refresh rotation + reuse revokes family
    status, obj = call("POST", "/api/v1/auth/refresh",
                       {"refresh_token": refresh})
    assert status == 200, obj
    token2 = obj["data"]["access_token"]
    status, obj = call("POST", "/api/v1/auth/refresh",
                       {"refresh_token": refresh})
    assert status == 401 and obj["error"]["code"] == "refresh_reused", obj
    status, obj = call("GET", "/api/v1/me", token=token2)
    assert status == 401, obj

    # envelope ingress: KV request in, encrypted KV respond out;
    # inner 401 stays inside, ingress transport is 200
    STORE.reset()
    inner = {"method": "POST", "path": "/api/v1/auth/login", "headers": [],
             "body": {"username": "demo", "password": "demo-pass-123"}}
    respond = envelope_call(inner)
    assert respond["status"] == 200, respond
    env_token = respond["body"]["data"]["access_token"]
    respond = envelope_call({
        "method": "GET", "path": "/api/v1/me",
        "headers": [["Authorization", f"Bearer {env_token}"]], "body": {}})
    assert respond["status"] == 200, respond
    assert respond["body"]["data"]["username"] == "demo", respond
    respond = envelope_call({"method": "GET", "path": "/api/v1/me",
                            "headers": [], "body": {}})
    assert respond["status"] == 401, respond
    # wrong client key cannot decrypt; unknown client classified
    status, obj = handle_envelope(
        encrypt_text("other-key", "{}"), "demo-client-1")
    assert status == 422 and obj["error"]["code"] == "envelope_undecryptable", obj
    status, obj = handle_envelope(encrypt_text(KEY, "{}"), "nope")
    assert status == 404 and obj["error"]["code"] == "unknown_client", obj
    # legacy login shape still works through envelope
    respond = envelope_call({"username": "demo", "password": "demo-pass-123"})
    assert respond["status"] == 200, respond
    assert respond["body"]["data"]["access_token"], respond

    print("ok fake-service (direct + envelope, dating/topup/token flows)")


if __name__ == "__main__":
    main()
