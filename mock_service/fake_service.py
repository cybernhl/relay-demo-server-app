#!/usr/bin/env python3
"""Fake-service API mock: dating + game top-up, one account/wallet.

Planning doc: docs/fake-service-api.md. Stdlib only, in-memory state.

Two entry shapes, same handlers:
  1. Direct REST (plain JSON, real HTTP status) for curl/debug:
       POST /api/v1/auth/login {"username": "...", "password": "..."}
       GET  /api/v1/me         Authorization: Bearer <access_token>
  2. Relay envelope ingress (the shape demo-client auto-posts):
       POST /mock-api/fake-service?client_id=<id>   body = bare envelope
     The decrypted plain is a KV request object:
       {"method": "GET", "path": "/api/v1/me",
        "headers": [["Authorization", "Bearer <access_token>"]],
        "query": [["limit", "20"]], "body": {...}}
     The encrypted respond plain is:
       {"status": 200, "headers": [["Content-Type", "application/json"]],
        "body": {"ok": true, "data": {...}, "request_id": "..."}}
     Inner errors (401/402/409...) stay inside the encrypted respond;
     the ingress itself answers 200 whenever the envelope decrypts, so a
     client that only checks transport status still receives the error
     body after server-side decryption. Undecryptable envelope -> 422
     plain error code only (no detail leak).

Keys come from FAKE_CLIENT_KEYS or DEMO_CLIENT_KEYS
("client-a:key1,client-b:key2"), the same value demo-server uses.
Seed accounts are fake demo data only; state resets on restart or
POST /__test__/reset. Never point real users/payments at this.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.envelope import EnvelopeError, decrypt_text, encrypt_text  # noqa: E402

MAX_BODY = 256 * 1024
OTP_DEMO_CODE = "123456"  # fake service: fixed code, documented as demo-only


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _req_id():
    return "req_" + secrets.token_hex(8)


class ApiError(Exception):
    def __init__(self, status, code, message, retryable=False, details=None):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.retryable, self.details = retryable, details


def err(status, code, message, **kw):
    raise ApiError(status, code, message, **kw)


# ---------------------------------------------------------------- store
class Store:
    """All fake state; reset() reseeds deterministically."""

    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        with self.lock:
            self.users = {}          # username -> user dict
            self.by_id = {}
            self.access = {}         # token -> {user_id, exp, family}
            self.refresh = {}        # token -> {user_id, family, used}
            self.otps = {}           # phone -> {code, exp, tries}
            self.orders = {}
            self.idempotency = {}    # (user_id, key) -> order_id
            self.matches = {}
            self.messages = {}
            self.notifications = {}
            self.login_fails = {}    # username -> {count, locked_until}
            self.seq = 0
            self._seed()

    def _id(self, prefix):
        self.seq += 1
        return f"{prefix}_{self.seq:04d}"

    def _seed(self):
        self._add_user("demo", "demo-pass-123", "小葵 🌻", coins=1200, gems=300)
        self._add_user("player2", "demo-pass-456", "阿哲", coins=80, gems=10)
        self.candidates = [
            {"user_id": "u_1001", "nickname": "Mika ミカ", "age": 26,
             "city": "台北", "tags": ["咖啡", "攝影", "貓"], "bio": "週末跑咖 ☕",
             "distance_km": 1.2, "likes_you": True, "vip": False},
            {"user_id": "u_1002", "nickname": "Ken", "age": 29, "city": "新北",
             "tags": ["健身", "遊戲"], "bio": "上分找隊友", "distance_km": 3.8,
             "likes_you": False, "vip": True},
            {"user_id": "u_1003", "nickname": "小雨", "age": 24, "city": "台中",
             "tags": ["電影", "旅行"], "bio": "", "distance_km": 12.0,
             "likes_you": True, "vip": False},
            {"user_id": "u_1004", "nickname": "Leo 🦁", "age": 31, "city": "高雄",
             "tags": ["音樂", "料理"], "bio": "會做義大利麵", "distance_km": 25.5,
             "likes_you": False, "vip": False},
            {"user_id": "u_1005", "nickname": "Nana", "age": 27, "city": "台北",
             "tags": ["瑜珈", "閱讀"], "bio": "晨型人", "distance_km": 0.6,
             "likes_you": False, "vip": True},
        ]
        self.gifts = [
            {"gift_id": "rose", "name": "玫瑰", "price_coins": 50, "hearts": 1},
            {"gift_id": "cake", "name": "蛋糕", "price_coins": 200, "hearts": 5},
            {"gift_id": "rocket", "name": "火箭", "price_coins": 1000, "hearts": 30},
        ]
        self.packs = [
            {"pack_id": "coins_s", "name": "金幣小包", "price_twd": 30,
             "coins": 300, "gems": 0, "bonus_coins": 30},
            {"pack_id": "coins_m", "name": "金幣中包", "price_twd": 150,
             "coins": 1600, "gems": 10, "bonus_coins": 240},
            {"pack_id": "gems_l", "name": "寶石大包", "price_twd": 490,
             "coins": 0, "gems": 650, "bonus_coins": 0},
            {"pack_id": "vip_month", "name": "VIP 月卡", "price_twd": 299,
             "coins": 1000, "gems": 100, "bonus_coins": 0, "vip_days": 30},
        ]

    def _add_user(self, username, password, nickname, coins, gems):
        uid = self._id("u")
        user = {
            "user_id": uid, "username": username,
            "password_hash": hashlib.sha256(
                ("fake-salt\x00" + password).encode()).hexdigest(),
            "nickname": nickname, "avatar_url": f"https://example.invalid/a/{uid}.png",
            "level": 7, "vip": False, "vip_expires_at": None,
            "coins": coins, "gems": gems, "hearts": 5,
            "bio": "假裝服務示範帳號", "city": "台北", "tags": ["示範"],
            "dating": {"profile_complete": True, "super_likes_left": 3},
            "game": {"server": "S1-星球", "character": "葵葵騎士",
                     "power": 12345, "guild": "示範公會"},
            "ledger": [], "checkin": {"last_date": None, "streak": 0},
            "gacha": {"pity": 0, "draws": 0},
            "created_at": _now(),
        }
        self.users[username] = user
        self.by_id[uid] = user
        self.notifications[uid] = [
            {"id": self._id("ntf"), "type": "system", "title": "歡迎來到心動星球",
             "body": "完成個人檔案可領 100 金幣", "read": False, "at": _now()},
            {"id": self._id("ntf"), "type": "dating", "title": "有人喜歡你",
             "body": "去探索頁看看是誰", "read": False, "at": _now()},
        ]
        return user

    # tokens ----------------------------------------------------------
    def issue_tokens(self, user, ttl=None, family=None):
        ttl = int(os.environ.get("FAKE_ACCESS_TTL", "3600")) if ttl is None else ttl
        family = family or secrets.token_hex(8)
        access = "at_" + secrets.token_urlsafe(24)
        refresh = "rt_" + secrets.token_urlsafe(24)
        self.access[access] = {"user_id": user["user_id"],
                               "exp": time.time() + ttl, "family": family}
        self.refresh[refresh] = {"user_id": user["user_id"],
                                 "family": family, "used": False}
        return {"access_token": access, "refresh_token": refresh,
                "token_type": "Bearer", "expires_in": ttl}

    def user_for_token(self, token):
        rec = self.access.get(token or "")
        if not rec:
            err(401, "token_invalid", "access token 無效，請重新登入")
        if rec["exp"] < time.time():
            err(401, "token_expired", "access token 已過期，請用 refresh_token 換新",
                retryable=True)
        return self.by_id[rec["user_id"]]

    def ledger(self, user, kind, delta_coins=0, delta_gems=0, note=""):
        user["coins"] += delta_coins
        user["gems"] += delta_gems
        entry = {"id": self._id("led"), "kind": kind,
                 "delta_coins": delta_coins, "delta_gems": delta_gems,
                 "coins_after": user["coins"], "gems_after": user["gems"],
                 "note": note, "at": _now()}
        user["ledger"].append(entry)
        return entry


STORE = Store()


# ---------------------------------------------------------------- helpers
def public_profile(user):
    return {k: user[k] for k in (
        "user_id", "username", "nickname", "avatar_url", "level", "vip",
        "vip_expires_at", "coins", "gems", "hearts", "bio", "city", "tags",
        "dating", "game", "created_at")}


def require(body, *fields):
    missing = [f for f in fields
               if not isinstance(body, dict) or body.get(f) in (None, "")]
    if missing:
        err(400, "validation_failed", "缺少必填欄位",
            details={"missing": missing})


def paginate(items, query):
    try:
        limit = min(max(int(query.get("limit", 20)), 1), 50)
    except ValueError:
        err(400, "validation_failed", "limit 必須是整數")
    offset = 0
    cursor = query.get("cursor")
    if cursor:
        try:
            offset = int(base64.urlsafe_b64decode(cursor.encode()).decode())
        except Exception:
            err(400, "cursor_invalid", "cursor 無效，請從第一頁重新拉")
    page = items[offset:offset + limit]
    nxt = offset + limit
    return {"items": page,
            "next_cursor": (base64.urlsafe_b64encode(str(nxt).encode()).decode()
                            if nxt < len(items) else None),
            "total": len(items)}


def auth_user(headers):
    values = [v for k, v in headers if k.lower() == "authorization"]
    if len(values) > 1:
        err(400, "duplicate_header", "Authorization header 重複")
    if not values or not values[0].lower().startswith("bearer "):
        err(401, "token_missing", "缺少 Authorization: Bearer <access_token>")
    return STORE.user_for_token(values[0][7:].strip())


# ---------------------------------------------------------------- handlers
# Each handler: (headers, query dict, body dict, path params) -> (status, data)
def h_config(headers, query, body, p):
    return 200, {"app_name": "心動星球 HeartPlanet（假裝服務）",
                 "min_app_version": "1.0.0", "latest_app_version": "1.2.0",
                 "force_update": False, "maintenance": False,
                 "features": {"dating": True, "gacha": True, "topup": True},
                 "server_time": _now()}


def h_register(headers, query, body, p):
    require(body, "username", "password")
    if len(str(body["password"])) < 8:
        err(400, "password_too_short", "密碼至少 8 碼")
    with STORE.lock:
        if body["username"] in STORE.users:
            err(409, "username_taken", "帳號已被註冊")
        user = STORE._add_user(body["username"], body["password"],
                               body.get("nickname") or body["username"],
                               coins=100, gems=0)
        tokens = STORE.issue_tokens(user)
    return 201, {**tokens, "user": public_profile(user)}


def h_login(headers, query, body, p):
    require(body, "username", "password")
    username = str(body["username"])
    with STORE.lock:
        fail = STORE.login_fails.get(username, {"count": 0, "locked_until": 0})
        if fail["locked_until"] > time.time():
            err(429, "login_locked", "登入失敗太多次，稍後再試", retryable=True,
                details={"retry_after_seconds":
                         int(fail["locked_until"] - time.time()) + 1})
        user = STORE.users.get(username)
        ok = user and secrets.compare_digest(
            user["password_hash"],
            hashlib.sha256(("fake-salt\x00" + str(body["password"])).encode()).hexdigest())
        if not ok:
            fail["count"] += 1
            if fail["count"] >= 5:
                fail["locked_until"] = time.time() + 60
                fail["count"] = 0
            STORE.login_fails[username] = fail
            err(401, "invalid_credentials", "帳號或密碼錯誤")
        STORE.login_fails.pop(username, None)
        ttl = None
        for k, v in headers:  # documented test hook: short-lived token
            if k.lower() == "x-debug-token-ttl" and _debug_hooks():
                ttl = min(max(int(v), 1), 3600)
        tokens = STORE.issue_tokens(user, ttl=ttl)
    return 200, {**tokens, "user": public_profile(user),
                 "device_echo": body.get("device")}


def h_otp_request(headers, query, body, p):
    require(body, "phone")
    with STORE.lock:
        STORE.otps[str(body["phone"])] = {
            "code": OTP_DEMO_CODE, "exp": time.time() + 300, "tries": 0}
    return 200, {"phone": body["phone"], "expires_in": 300,
                 "demo_hint": f"假裝服務固定驗證碼 {OTP_DEMO_CODE}（正式服務不會回傳）"}


def h_otp_verify(headers, query, body, p):
    require(body, "phone", "code")
    with STORE.lock:
        rec = STORE.otps.get(str(body["phone"]))
        if not rec or rec["exp"] < time.time():
            err(401, "otp_expired", "驗證碼過期或未申請", retryable=True)
        rec["tries"] += 1
        if rec["tries"] > 5:
            err(429, "otp_too_many_tries", "驗證次數過多", retryable=True)
        if str(body["code"]) != rec["code"]:
            err(401, "otp_invalid", "驗證碼錯誤")
        username = "phone_" + re.sub(r"\D", "", str(body["phone"]))[-6:]
        user = STORE.users.get(username) or STORE._add_user(
            username, secrets.token_hex(16), "手機用戶", coins=100, gems=0)
        tokens = STORE.issue_tokens(user)
    return 200, {**tokens, "user": public_profile(user)}


def h_refresh(headers, query, body, p):
    require(body, "refresh_token")
    with STORE.lock:
        rec = STORE.refresh.get(str(body["refresh_token"]))
        if not rec:
            err(401, "refresh_invalid", "refresh token 無效")
        if rec["used"]:  # reuse of rotated token: revoke whole family
            fam = rec["family"]
            STORE.access = {k: v for k, v in STORE.access.items()
                            if v["family"] != fam}
            STORE.refresh = {k: v for k, v in STORE.refresh.items()
                             if v["family"] != fam}
            err(401, "refresh_reused", "refresh token 已被使用，整組登入已撤銷")
        rec["used"] = True
        user = STORE.by_id[rec["user_id"]]
        tokens = STORE.issue_tokens(user, family=rec["family"])
    return 200, {**tokens, "user": public_profile(user)}


def h_logout(headers, query, body, p):
    user = auth_user(headers)
    token = [v for k, v in headers if k.lower() == "authorization"][0][7:].strip()
    with STORE.lock:
        fam = STORE.access.pop(token, {}).get("family")
        STORE.refresh = {k: v for k, v in STORE.refresh.items()
                         if v["family"] != fam}
    return 200, {"logged_out": True, "user_id": user["user_id"]}


def h_me(headers, query, body, p):
    return 200, public_profile(auth_user(headers))


def h_me_patch(headers, query, body, p):
    user = auth_user(headers)
    if not isinstance(body, dict) or not body:
        err(400, "validation_failed", "沒有可更新欄位")
    with STORE.lock:
        for field in ("nickname", "bio", "city"):
            if field in body:
                if not isinstance(body[field], str) or len(body[field]) > 200:
                    err(400, "validation_failed", f"{field} 必須是 ≤200 字字串")
                user[field] = body[field]
        if "tags" in body:
            if (not isinstance(body["tags"], list) or len(body["tags"]) > 10
                    or not all(isinstance(t, str) for t in body["tags"])):
                err(400, "validation_failed", "tags 必須是 ≤10 個字串的陣列")
            user["tags"] = body["tags"]
    return 200, public_profile(user)


def h_wallet(headers, query, body, p):
    user = auth_user(headers)
    return 200, {"coins": user["coins"], "gems": user["gems"],
                 "hearts": user["hearts"],
                 "ledger": list(reversed(user["ledger"][-20:]))}


def h_discover(headers, query, body, p):
    auth_user(headers)
    return 200, paginate(STORE.candidates, query)


def h_swipe(headers, query, body, p):
    user = auth_user(headers)
    require(body, "target_id", "action")
    if body["action"] not in ("like", "pass", "superlike"):
        err(400, "validation_failed", "action 必須是 like/pass/superlike")
    cand = next((c for c in STORE.candidates
                 if c["user_id"] == body["target_id"]), None)
    if not cand:
        err(404, "target_not_found", "對象不存在")
    with STORE.lock:
        if body["action"] == "superlike":
            if user["dating"]["super_likes_left"] <= 0:
                err(402, "insufficient_super_likes", "super like 用完了")
            user["dating"]["super_likes_left"] -= 1
        matched = body["action"] in ("like", "superlike") and cand["likes_you"]
        match = None
        if matched:
            mid = "match_" + "_".join(sorted([user["user_id"], cand["user_id"]]))
            match = STORE.matches.setdefault(mid, {
                "match_id": mid, "with": cand, "created_at": _now(),
                "last_message": None})
            STORE.messages.setdefault(mid, [])
    return 200, {"action": body["action"], "matched": matched, "match": match,
                 "super_likes_left": user["dating"]["super_likes_left"]}


def h_matches(headers, query, body, p):
    user = auth_user(headers)
    mine = [m for mid, m in STORE.matches.items()
            if user["user_id"] in mid]
    return 200, paginate(mine, query)


def _match_for(user, match_id):
    match = STORE.matches.get(match_id)
    if not match or user["user_id"] not in match_id:
        err(404, "match_not_found", "配對不存在或無權限")
    return match


def h_messages_get(headers, query, body, p):
    user = auth_user(headers)
    _match_for(user, p["match_id"])
    return 200, paginate(STORE.messages.get(p["match_id"], []), query)


def h_messages_post(headers, query, body, p):
    user = auth_user(headers)
    match = _match_for(user, p["match_id"])
    require(body, "text")
    if len(str(body["text"])) > 1000:
        err(400, "validation_failed", "訊息 ≤1000 字")
    msg = {"id": STORE._id("msg"), "from": user["user_id"],
           "text": body["text"], "at": _now()}
    with STORE.lock:
        STORE.messages[p["match_id"]].append(msg)
        match["last_message"] = msg
    return 201, msg


def h_gifts(headers, query, body, p):
    auth_user(headers)
    return 200, {"items": STORE.gifts}


def h_gift_send(headers, query, body, p):
    user = auth_user(headers)
    require(body, "target_id", "gift_id")
    qty = body.get("qty", 1)
    if not isinstance(qty, int) or not 1 <= qty <= 99:
        err(400, "validation_failed", "qty 必須是 1..99 整數")
    gift = next((g for g in STORE.gifts if g["gift_id"] == body["gift_id"]), None)
    if not gift:
        err(404, "gift_not_found", "禮物不存在")
    cost = gift["price_coins"] * qty
    with STORE.lock:
        if user["coins"] < cost:
            err(402, "insufficient_coins", "金幣不足，請先儲值",
                details={"need": cost, "have": user["coins"]})
        entry = STORE.ledger(user, "gift_send", delta_coins=-cost,
                             note=f"{gift['name']} x{qty} → {body['target_id']}")
        user["hearts"] += gift["hearts"] * qty
    return 200, {"sent": True, "gift": gift, "qty": qty, "cost_coins": cost,
                 "coins_after": user["coins"], "hearts_after": user["hearts"],
                 "ledger_id": entry["id"]}


def h_catalog(headers, query, body, p):
    auth_user(headers)
    return 200, {"items": STORE.packs, "currency": "TWD"}


def h_order_create(headers, query, body, p):
    user = auth_user(headers)
    require(body, "pack_id", "idempotency_key")
    pack = next((x for x in STORE.packs if x["pack_id"] == body["pack_id"]), None)
    if not pack:
        err(404, "pack_not_found", "儲值方案不存在")
    channel = body.get("channel", "card")
    if channel not in ("card", "linepay", "apple", "google"):
        err(400, "validation_failed", "channel 不支援")
    with STORE.lock:
        key = (user["user_id"], str(body["idempotency_key"]))
        if key in STORE.idempotency:  # replay: same order, no duplicate
            return 200, {**STORE.orders[STORE.idempotency[key]],
                         "idempotent_replay": True}
        order = {"order_id": STORE._id("ord"), "user_id": user["user_id"],
                 "pack": pack, "channel": channel, "amount_twd": pack["price_twd"],
                 "status": "pending", "created_at": _now(), "paid_at": None,
                 "pay_url": f"https://example.invalid/pay/{secrets.token_hex(6)}"}
        STORE.orders[order["order_id"]] = order
        STORE.idempotency[key] = order["order_id"]
    return 201, order


def _order_for(user, order_id):
    order = STORE.orders.get(order_id)
    if not order or order["user_id"] != user["user_id"]:
        err(404, "order_not_found", "訂單不存在或無權限")
    return order


def h_order_get(headers, query, body, p):
    return 200, _order_for(auth_user(headers), p["order_id"])


def h_order_pay(headers, query, body, p):
    user = auth_user(headers)
    order = _order_for(user, p["order_id"])
    require(body, "method_token")
    with STORE.lock:
        if order["status"] == "paid":  # idempotent: never credit twice
            return 200, {**order, "idempotent_replay": True,
                         "coins_after": user["coins"], "gems_after": user["gems"]}
        if body["method_token"] == "tok_fake_decline":
            err(402, "payment_declined", "付款被拒（假裝金流）", retryable=True)
        if body["method_token"] != "tok_fake_ok":
            err(400, "validation_failed",
                "method_token 假裝值：tok_fake_ok 成功 / tok_fake_decline 拒絕")
        pack = order["pack"]
        STORE.ledger(user, "topup", delta_coins=pack["coins"] + pack["bonus_coins"],
                     delta_gems=pack["gems"], note=order["order_id"])
        if pack.get("vip_days"):
            user["vip"] = True
            user["vip_expires_at"] = _now()
        order["status"] = "paid"
        order["paid_at"] = _now()
        order["receipt"] = {"receipt_id": STORE._id("rcpt"),
                            "amount_twd": order["amount_twd"]}
    return 200, {**order, "coins_after": user["coins"],
                 "gems_after": user["gems"], "vip": user["vip"]}


def h_gacha(headers, query, body, p):
    user = auth_user(headers)
    count = (body or {}).get("count", 1)
    if count not in (1, 10):
        err(400, "validation_failed", "count 只能 1 或 10")
    cost = 30 * count
    with STORE.lock:
        if user["gems"] < cost:
            err(402, "insufficient_gems", "寶石不足，請先儲值",
                details={"need": cost, "have": user["gems"]})
        STORE.ledger(user, "gacha", delta_gems=-cost, note=f"draw x{count}")
        results = []
        for _ in range(count):
            user["gacha"]["draws"] += 1
            user["gacha"]["pity"] += 1
            # deterministic fake RNG so tomorrow's run is reproducible
            roll = int(hashlib.sha256(
                f"{user['user_id']}:{user['gacha']['draws']}".encode()
            ).hexdigest()[:8], 16) % 100
            if user["gacha"]["pity"] >= 10 or roll < 3:
                rarity, user["gacha"]["pity"] = "SSR", 0
            elif roll < 20:
                rarity = "SR"
            else:
                rarity = "R"
            results.append({"rarity": rarity,
                            "item": {"SSR": "星球公主", "SR": "貓耳騎士",
                                     "R": "史萊姆"}[rarity]})
    return 200, {"results": results, "cost_gems": cost,
                 "gems_after": user["gems"], "pity": user["gacha"]["pity"]}


def h_checkin(headers, query, body, p):
    user = auth_user(headers)
    today = datetime.now(timezone.utc).date().isoformat()
    with STORE.lock:
        if user["checkin"]["last_date"] == today:
            err(409, "already_checked_in", "今天已簽到")
        user["checkin"] = {"last_date": today,
                           "streak": user["checkin"]["streak"] + 1}
        reward = 50 * min(user["checkin"]["streak"], 7)
        STORE.ledger(user, "checkin", delta_coins=reward, note=today)
    return 200, {"date": today, "streak": user["checkin"]["streak"],
                 "reward_coins": reward, "coins_after": user["coins"]}


def h_leaderboard(headers, query, body, p):
    auth_user(headers)
    rows = [{"rank": i + 1, "nickname": n, "power": 20000 - i * 1377}
            for i, n in enumerate(["星球第一", "葵葵騎士", "Mika", "Ken", "Nana"])]
    return 200, {"scope": query.get("scope", "server"), "items": rows}


def h_notifications(headers, query, body, p):
    user = auth_user(headers)
    return 200, paginate(STORE.notifications.get(user["user_id"], []), query)


def h_notification_read(headers, query, body, p):
    user = auth_user(headers)
    for n in STORE.notifications.get(user["user_id"], []):
        if n["id"] == p["id"]:
            n["read"] = True
            return 200, n
    err(404, "notification_not_found", "通知不存在")


def h_report(headers, query, body, p):
    user = auth_user(headers)
    require(body, "target_type", "target_id", "reason")
    return 201, {"report_id": STORE._id("rpt"), "status": "received",
                 "reporter": user["user_id"]}


def h_avatar_presign(headers, query, body, p):
    user = auth_user(headers)
    require(body, "filename", "content_type")
    if body["content_type"] not in ("image/png", "image/jpeg", "image/webp"):
        err(400, "validation_failed", "content_type 只接受 png/jpeg/webp")
    token = secrets.token_hex(8)
    return 200, {"upload_url": f"https://example.invalid/upload/{token}",
                 "upload_token": token, "expires_in": 600,
                 "note": "假裝 presign：不真的上傳，complete 直接換頭像"}


def h_avatar_complete(headers, query, body, p):
    user = auth_user(headers)
    require(body, "upload_token")
    user["avatar_url"] = f"https://example.invalid/a/{body['upload_token']}.png"
    return 200, {"avatar_url": user["avatar_url"]}


ROUTES = [
    ("GET", r"/api/v1/config/app", h_config),
    ("POST", r"/api/v1/auth/register", h_register),
    ("POST", r"/api/v1/auth/login", h_login),
    ("POST", r"/api/v1/auth/otp/request", h_otp_request),
    ("POST", r"/api/v1/auth/otp/verify", h_otp_verify),
    ("POST", r"/api/v1/auth/refresh", h_refresh),
    ("POST", r"/api/v1/auth/logout", h_logout),
    ("GET", r"/api/v1/me", h_me),
    ("PATCH", r"/api/v1/me", h_me_patch),
    ("GET", r"/api/v1/me/wallet", h_wallet),
    ("GET", r"/api/v1/dating/discover", h_discover),
    ("POST", r"/api/v1/dating/swipe", h_swipe),
    ("GET", r"/api/v1/dating/matches", h_matches),
    ("GET", r"/api/v1/dating/matches/(?P<match_id>[^/]+)/messages", h_messages_get),
    ("POST", r"/api/v1/dating/matches/(?P<match_id>[^/]+)/messages", h_messages_post),
    ("GET", r"/api/v1/dating/gifts", h_gifts),
    ("POST", r"/api/v1/dating/gifts/send", h_gift_send),
    ("GET", r"/api/v1/game/catalog", h_catalog),
    ("POST", r"/api/v1/game/topup/orders", h_order_create),
    ("GET", r"/api/v1/game/topup/orders/(?P<order_id>[^/]+)", h_order_get),
    ("POST", r"/api/v1/game/topup/orders/(?P<order_id>[^/]+)/pay", h_order_pay),
    ("POST", r"/api/v1/game/gacha/draw", h_gacha),
    ("POST", r"/api/v1/game/checkin", h_checkin),
    ("GET", r"/api/v1/game/leaderboard", h_leaderboard),
    ("GET", r"/api/v1/notifications", h_notifications),
    ("POST", r"/api/v1/notifications/(?P<id>[^/]+)/read", h_notification_read),
    ("POST", r"/api/v1/reports", h_report),
    ("POST", r"/api/v1/uploads/avatar/presign", h_avatar_presign),
    ("POST", r"/api/v1/uploads/avatar/complete", h_avatar_complete),
]


def _debug_hooks():
    return os.environ.get("FAKE_DEBUG_HOOKS", "1") not in ("0", "false", "")


def dispatch(method, path, headers, query, body):
    """headers: list[(k,v)] (duplicates preserved); returns (status, obj)."""
    rid = _req_id()
    try:
        if _debug_hooks():
            for k, v in headers:
                lk = k.lower()
                if lk == "x-debug-delay-ms":
                    time.sleep(min(max(int(v), 0), 5000) / 1000)
                elif lk == "x-debug-status" and int(v) in (429, 500, 503):
                    err(int(v), "debug_forced_status",
                        f"X-Debug-Status 強制 {v}（測試 hook）", retryable=True,
                        details={"retry_after_seconds": 1} if int(v) == 429 else None)
        path_matched = False
        for route_method, pattern, handler in ROUTES:
            m = re.fullmatch(pattern, path)
            if not m:
                continue
            path_matched = True
            if route_method != method:
                continue
            status, data = handler(headers, query, body or {}, m.groupdict())
            return status, {"ok": True, "data": data, "request_id": rid,
                            "server_time": _now()}
        if path_matched:
            err(405, "method_not_allowed", f"{method} 不支援此路徑")
        err(404, "not_found", f"路徑不存在：{method} {path}")
    except ApiError as exc:
        error = {"code": exc.code, "message": exc.message,
                 "retryable": exc.retryable}
        if exc.details:
            error["details"] = exc.details
        return exc.status, {"ok": False, "error": error, "request_id": rid,
                            "server_time": _now()}
    except (ValueError, TypeError) as exc:
        return 400, {"ok": False, "request_id": rid, "server_time": _now(),
                     "error": {"code": "validation_failed",
                               "message": str(exc), "retryable": False}}


# ---------------------------------------------------------------- envelope
def client_keys():
    raw = os.environ.get("FAKE_CLIENT_KEYS") or os.environ.get("DEMO_CLIENT_KEYS", "")
    keys = {}
    for pair in raw.split(","):
        pair = pair.strip()
        if ":" in pair:
            cid, key = pair.split(":", 1)
            keys[cid.strip()] = key.strip()
    return keys


def handle_envelope(envelope, client_id):
    """Returns (http_status, plain_obj_or_envelope)."""
    keys = client_keys()
    if not keys:
        return 503, {"ok": False, "error": {
            "code": "mock_key_not_configured",
            "message": "mock 未設 FAKE_CLIENT_KEYS/DEMO_CLIENT_KEYS"}}
    if client_id:
        if client_id not in keys:
            return 404, {"ok": False, "error": {
                "code": "unknown_client", "message": f"未知 client_id：{client_id}"}}
        candidates = [(client_id, keys[client_id])]
    else:
        candidates = list(keys.items())
    plain = key = cid = None
    for cand_id, cand_key in candidates:
        try:
            plain = decrypt_text(cand_key, envelope)
            key, cid = cand_key, cand_id
            break
        except EnvelopeError:
            continue
    if plain is None:
        return 422, {"ok": False, "error": {
            "code": "envelope_undecryptable",
            "message": "envelope 解不開（key 不對或被竄改）"}}
    try:
        inner = json.loads(plain)
    except ValueError:
        inner = None
    if isinstance(inner, dict) and "method" in inner and "path" in inner:
        headers = [(str(k), str(v)) for k, v in inner.get("headers", [])]
        query = inner.get("query") or {}
        if isinstance(query, list):
            query = dict(query)
        status, obj = dispatch(str(inner["method"]).upper(),
                               str(inner["path"]).split("?")[0],
                               headers, query, inner.get("body") or {})
    elif isinstance(inner, dict) and "username" in inner and "password" in inner:
        # legacy login shape from earlier demos
        status, obj = dispatch("POST", "/api/v1/auth/login", [], {}, inner)
    else:
        status, obj = 400, {"ok": False, "error": {
            "code": "bad_inner_request",
            "message": "明碼需是 KV request {method,path,headers,query,body}"},
            "request_id": _req_id(), "server_time": _now()}
    respond_plain = json.dumps(
        {"status": status,
         "headers": [["Content-Type", "application/json; charset=utf-8"],
                     ["X-Client-Id", cid]],
         "body": obj}, ensure_ascii=False)
    return 200, encrypt_text(key, respond_plain)


# ---------------------------------------------------------------- http
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"[fake-service] {self.command} {self.path}", flush=True)

    def _send(self, code, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, Authorization, X-Debug-Status, "
                         "X-Debug-Delay-Ms, X-Debug-Token-Ttl")
        self.send_header("Access-Control-Allow-Methods",
                         "GET, POST, PATCH, OPTIONS")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise ApiError(413, "payload_too_large", "body 超過 256KB")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _handle(self, method):
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/":
                return self._send(200, {
                    "ok": True, "service": "心動星球 HeartPlanet（假裝服務 mock）",
                    "docs": "docs/fake-service-api.md",
                    "envelope_ingress": "POST /mock-api/fake-service?client_id=",
                    "routes": [f"{m} {p}" for m, p, _ in ROUTES]})
            if parsed.path == "/__test__/reset" and method == "POST":
                STORE.reset()
                return self._send(200, {"ok": True, "data": {"reset": True}})
            body = self._body() if method in ("POST", "PATCH") else {}
            if parsed.path == "/mock-api/fake-service":
                if method != "POST":
                    return self._send(405, {"ok": False, "error": {
                        "code": "method_not_allowed", "message": "只接受 POST"}})
                cid = dict(parse_qsl(parsed.query)).get("client_id")
                if isinstance(body, dict) and "envelope" in body:
                    cid = body.get("client_id") or cid
                    body = body["envelope"]
                status, obj = handle_envelope(body, cid)
                return self._send(status, obj)
            headers = [(k, v) for k, v in self.headers.items()]
            status, obj = dispatch(method, parsed.path, headers,
                                   dict(parse_qsl(parsed.query)), body)
            return self._send(status, obj)
        except ApiError as exc:
            return self._send(exc.status, {"ok": False, "error": {
                "code": exc.code, "message": exc.message}})
        except (ValueError, UnicodeDecodeError):
            return self._send(400, {"ok": False, "error": {
                "code": "bad_json", "message": "body 不是合法 JSON"}})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PATCH(self):
        self._handle("PATCH")

    def do_OPTIONS(self):
        self._send(204, {})


def main(argv=None):
    ap = argparse.ArgumentParser(description="假裝服務 API mock（交友+遊戲儲值）")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8793)
    args = ap.parse_args(argv)
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    keys = client_keys()
    print(f"fake-service mock: http://{args.host}:{args.port}/ "
          f"envelope ingress: /mock-api/fake-service?client_id=<id> "
          f"clients={sorted(keys) or '（未設 key，direct REST 仍可用）'}",
          flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
