"""Server-side demo web UI: set a key, encrypt client requests,
decrypt encrypted responds, and host a mock API server.

Flow (Sit spec): client UI sends a plain request here; this side
encrypts it with the UI-set key and returns the ciphertext; the
client posts the ciphertext to its configured post URL (default:
the mock API server below); the API server returns an encrypted
respond; the client hands it back here; this side decrypts it with
the same key and returns the plain respond for the client UI.

Link honesty: this page talks to the client demo over a direct
local HTTP link built into the demos. The real server SDK facade
(relay_sdk_server.sdk.RelayServerSdk, via PYTHONPATH) is detected
and reported in the UI, but a matched SDK session needs marketplace
config and is not started by this page. The key lives only in this
process memory: never written to disk/repo, never returned, never
logged (request logs carry method + path + status only).
"""
import importlib.util
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.envelope import EnvelopeError, decrypt_text, encrypt_text, key_fingerprint


class KeyNotSet(RuntimeError):
    pass


class DemoState:
    """In-memory multi-client keys + step events shown in the UI.

    Each client_id has its own key; keys never leave this process
    (snapshots carry fingerprints only). Debug off = events keep
    titles only, no plain/cipher payloads recorded.
    """

    def __init__(self, debug=True):
        self._lock = threading.Lock()
        self._clients = {}  # id -> {name,key,enabled,count,last}
        self.debug = debug
        self.events = []

    def _event(self, kind, title, payload=""):
        with self._lock:
            self.events.append({
                "time": time.strftime("%H:%M:%S"),
                "kind": kind, "title": title,
                "payload": str(payload)[:2000] if self.debug else "",
            })
            del self.events[:-100]

    # --- client key management ---
    def upsert_client(self, client_id, key, name=None):
        if not isinstance(client_id, str) or not client_id.strip():
            raise ValueError("client_id must be a non-empty string")
        if not isinstance(key, str) or not key:
            raise ValueError("key must be a non-empty string")
        client_id = client_id.strip()
        with self._lock:
            old = self._clients.get(client_id, {})
            self._clients[client_id] = {
                "name": name or old.get("name") or client_id, "key": key,
                "enabled": old.get("enabled", True),
                "count": old.get("count", 0), "last": old.get("last")}
        self._event("key", f"client {client_id} key 已設定（只存記憶體）",
                    f"fingerprint={key_fingerprint(key)} length={len(key)}")
        return self.list_clients()

    def remove_client(self, client_id):
        with self._lock:
            self._clients.pop(client_id, None)
        self._event("key", f"client {client_id} 已刪除")
        return self.list_clients()

    def set_client_enabled(self, client_id, enabled):
        with self._lock:
            if client_id not in self._clients:
                raise ValueError(f"unknown client: {client_id}")
            self._clients[client_id]["enabled"] = bool(enabled)
        return self.list_clients()

    def list_clients(self):
        with self._lock:
            return [{"client_id": cid, "name": c["name"],
                     "fingerprint": key_fingerprint(c["key"]),
                     "enabled": c["enabled"], "request_count": c["count"],
                     "last_seen": c["last"]}
                    for cid, c in sorted(self._clients.items())]

    def set_debug(self, enabled):
        self.debug = bool(enabled)
        self._event("debug", f"debug {'開啟：記錄明碼/密文內容' if self.debug else '關閉：只記步驟標題'}")
        return {"debug": self.debug}

    # --- legacy single-key API (client_id="default") ---
    def set_key(self, key):
        self.upsert_client("default", key)
        return self.key_status()

    def clear_key(self):
        with self._lock:
            self._clients.pop("default", None)
        self._event("key", "key 已清除")
        return self.key_status()

    def key_status(self):
        with self._lock:
            c = self._clients.get("default")
        if c is None:
            return {"key_set": False, "fingerprint": None, "key_length": 0}
        return {"key_set": True, "fingerprint": key_fingerprint(c["key"]),
                "key_length": len(c["key"])}

    def _resolve(self, client_id):
        """Return (client_id, key). No id: default, else sole enabled."""
        with self._lock:
            clients = dict(self._clients)
        if client_id:
            c = clients.get(client_id)
            if c is None:
                raise KeyNotSet(f"unknown client: {client_id}（先在 server UI/環境變數建此 client）")
            if not c["enabled"]:
                raise KeyNotSet(f"client {client_id} 已停用")
            return client_id, c["key"]
        if "default" in clients and clients["default"]["enabled"]:
            return "default", clients["default"]["key"]
        enabled = [(i, c) for i, c in clients.items() if c["enabled"]]
        if len(enabled) == 1:
            return enabled[0][0], enabled[0][1]["key"]
        if not enabled:
            raise KeyNotSet("server 尚未設定任何 client key：請先設定 key")
        raise KeyNotSet("多組 client keys：request 需帶 client_id 指明用哪一組")

    def _touch(self, client_id):
        with self._lock:
            c = self._clients.get(client_id)
            if c:
                c["count"] += 1
                c["last"] = time.strftime("%H:%M:%S")

    def encrypt_request(self, plain, client_id=None):
        if not isinstance(plain, str) or plain == "":
            raise ValueError("plain request must be a non-empty string")
        cid, key = self._resolve(client_id)
        envelope = encrypt_text(key, plain)
        self._touch(cid)
        self._event("encrypt", f"[{cid}] 收到 client 明碼 request → 用該 client key 加密，密文丟回 client",
                    json.dumps({"client_id": cid, "plain": plain, "envelope": envelope},
                               ensure_ascii=False, indent=2))
        return envelope

    def decrypt_respond(self, envelope, client_id=None):
        cid, key = self._resolve(client_id)
        plain = decrypt_text(key, envelope)  # server-sdk decrypts here
        self._touch(cid)
        self._event("decrypt", f"[{cid}] 收到加密 respond → server 端用 key 解密（debug 可看），丟回 client",
                    json.dumps({"client_id": cid, "envelope": envelope, "plain": plain},
                               ensure_ascii=False, indent=2))
        return plain

    def mock_api(self, envelope, client_id=None):
        """Mock target API: holds same key(s), decrypts, builds respond
        (login shape -> access_token), encrypts back. Without client_id
        it tries each enabled client key (envelope carries no id)."""
        if client_id:
            candidates = [self._resolve(client_id)]
        else:
            with self._lock:
                candidates = [(i, c["key"]) for i, c in self._clients.items() if c["enabled"]]
            if not candidates:
                raise KeyNotSet("server 尚未設定任何 client key：請先設定 key")
        last_exc = None
        for cid, key in candidates:
            try:
                plain = decrypt_text(key, envelope)
                break
            except EnvelopeError as exc:
                last_exc = exc
        else:
            raise last_exc
        try:
            echo = json.loads(plain)
        except ValueError:
            echo = plain
        respond = {"ok": True, "mock_api": True, "client_id": cid,
                   "respond_time": time.strftime("%Y-%m-%d %H:%M:%S")}
        if isinstance(echo, dict) and "username" in echo and "password" in echo:
            respond.update({"access_token": "demo-" + secrets.token_hex(16),
                            "token_type": "Bearer", "expires_in": 3600,
                            "username": echo["username"]})
        else:
            respond["echo"] = echo
        respond_plain = json.dumps(respond, ensure_ascii=False)
        respond_envelope = encrypt_text(key, respond_plain)
        self._touch(cid)
        self._event("mock", f"[{cid}] mock API 收到密文 → 解密處理 → 回加密 respond",
                    json.dumps({"request_plain": plain,
                                "respond_plain": respond_plain,
                                "respond_envelope": respond_envelope},
                               ensure_ascii=False, indent=2))
        return respond_envelope

    def snapshot(self):
        with self._lock:
            events = list(self.events)
        return {**self.key_status(), "clients": self.list_clients(),
                "debug": self.debug, "events": events, "sdk": sdk_status()}


def state_from_env():
    """Build state from DEMO_CLIENT_KEYS="id:key,id2:key2" + DEMO_DEBUG."""
    state = DemoState(debug=os.environ.get("DEMO_DEBUG", "1") not in ("0", "false", ""))
    raw = os.environ.get("DEMO_CLIENT_KEYS", "")
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair:
            continue
        cid, sep, key = pair.partition(":")
        if not sep or not cid.strip() or not key:
            raise ValueError("DEMO_CLIENT_KEYS format: client-a:key1,client-b:key2")
        state.upsert_client(cid.strip(), key)
    return state


def sdk_status():
    """Report the real SDK facade presence; never start a session here."""
    try:
        spec = importlib.util.find_spec("relay_sdk_server.sdk")
    except Exception as exc:  # parent package import problem
        return {"found": False, "detail": f"facade lookup failed: {type(exc).__name__}"}
    if spec is None:
        return {"found": False,
                "detail": "PYTHONPATH 上找不到 relay_sdk_server；本頁走 demo 內建鏈路"}
    try:
        from relay_sdk_server.sdk import RelayServerSdk
    except Exception as exc:
        return {"found": True,
                "detail": f"facade 存在但 import 失敗（{type(exc).__name__}: {exc}）；"
                          "本頁走 demo 內建鏈路"}
    return {"found": True,
            "detail": f"真 SDK facade 可 import：{RelayServerSdk.__module__}."
                      f"{RelayServerSdk.__name__}（媒合 session 需 marketplace "
                      "config，本頁不啟動；本頁走 demo 內建鏈路）"}


PAGE = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Relay Demo Server — key 加密端</title>
<style>
 body{font-family:system-ui,-apple-system,"PingFang TC","Microsoft JhengHei",sans-serif;
  margin:0;background:#0f1420;color:#e8ecf4}
 main{max-width:880px;margin:0 auto;padding:24px 16px 48px}
 h1{font-size:22px;margin:0 0 4px} .sub{color:#9fb0c9;font-size:13px;line-height:1.6}
 .card{background:#171e2e;border:1px solid #2a3550;border-radius:12px;padding:16px;margin:14px 0}
 label{display:block;font-size:13px;color:#9fb0c9;margin:10px 0 4px}
 input{width:100%;box-sizing:border-box;background:#0f1420;color:#e8ecf4;
  border:1px solid #2a3550;border-radius:8px;padding:10px;font-size:15px}
 button{background:#2f6fed;color:#fff;border:0;border-radius:8px;padding:10px 18px;
  font-size:15px;cursor:pointer;margin:10px 8px 0 0}
 button.ghost{background:#232c44} button:disabled{opacity:.5}
 .ok{color:#4ade80}.warn{color:#fbbf24}.err{color:#f87171}
 .step{border-left:3px solid #2f6fed;padding:8px 12px;margin:10px 0;background:#131a29;
  border-radius:0 8px 8px 0}
 .step .t{font-weight:600;font-size:14px}.step .time{color:#9fb0c9;font-size:12px}
 pre{white-space:pre-wrap;word-break:break-all;background:#0b0f18;border-radius:8px;
  padding:10px;font-size:12px;max-height:260px;overflow:auto}
 code{background:#232c44;padding:1px 6px;border-radius:4px}
</style></head><body><main>
<h1>Relay Demo Server（加密 / 解密端）</h1>
<p class="sub">流程：client UI 送明碼 request → 本頁設定的 key 加密 → 密文回 client 自動打出 →
API server 回加密 respond → client 拋回本頁解密 → client UI 顯示明碼 respond。<br>
鏈路標示：本頁與 client demo 之間是 <b>demo 內建本機 HTTP 鏈路</b>；真 SDK facade 狀態見下方卡片。</p>

<div class="card">
 <div style="font-weight:700">1. 設定 key</div>
 <label>Key（只存本 process 記憶體，不落 repo、不印 log、不回傳）</label>
 <input id="key" type="password" autocomplete="off" placeholder="輸入一組 key">
 <button id="setKey">設定 key</button>
 <button id="clearKey" class="ghost">清除 key</button>
 <p id="keyStatus" class="sub">載入中…</p>
 <p class="sub">mock API server：<code id="mockUrl"></code>（與本頁同 process，
 模擬真 API server 已持有同一把 key；client 的 post URL 預設指這裡，
 Sit 實測時改成內部可用網址，該 API 需支援 app/envelope.py 格式）</p>
</div>

<div class="card">
 <div style="font-weight:700">多組 clients keys</div>
 <label>client_id</label><input id="cid" placeholder="demo-client-1">
 <label>該 client 的 key</label><input id="ckey" type="password" autocomplete="off">
 <button id="addClient">新增/更新 client</button>
 <button id="toggleDebug" class="ghost">切換 Debug</button>
 <div id="clients" class="sub">載入中…</div>
</div>

<div class="card">
 <div style="font-weight:700">真 SDK facade 狀態</div>
 <p id="sdk" class="sub">載入中…</p>
</div>

<div class="card">
 <div style="font-weight:700">2. 每步驟即時顯示</div>
 <div id="events"><p class="sub">尚無事件。設定 key 後，到 client UI 送出明碼 request。</p></div>
</div>
</main>
<script>
const $=id=>document.getElementById(id);
$("mockUrl").textContent=location.origin+"/mock-api/echo";
async function refresh(){
  const s=await (await fetch("/api/state")).json();
  $("keyStatus").innerHTML=s.key_set
    ? '<span class="ok">● key 已設定</span> fingerprint=<code>'+s.fingerprint+
      '</code> length='+s.key_length
    : '<span class="warn">● key 未設定</span>（client 送出會被擋下並提示）';
  $("sdk").textContent=(s.sdk.found?"✓ ":"✗ ")+s.sdk.detail;
  $("clients").innerHTML="debug="+(s.debug?"開（記錄內容）":"關（只記標題）")+"<br>"+
    (s.clients.length?s.clients.map(c=>(c.enabled?"● ":"○ ")+c.client_id+
      " fp=<code>"+c.fingerprint+"</code> 次數="+c.request_count+
      " 最後="+(c.last_seen||"-")).join("<br>"):"尚無 client");
  if(s.events.length){
    $("events").innerHTML=s.events.slice().reverse().map(e=>
      '<div class="step"><span class="time">'+e.time+'</span> '+
      '<span class="t">'+e.title+'</span>'+
      (e.payload?'<pre>'+e.payload.replace(/&/g,"&amp;").replace(/</g,"&lt;")+'</pre>':'')+
      '</div>').join("");
  }
}
$("setKey").onclick=async()=>{
  const key=$("key").value;
  const r=await fetch("/api/key",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({key})});
  const d=await r.json();
  if(!r.ok){alert(d.error||"設定失敗");return;}
  $("key").value=""; refresh();
};
$("clearKey").onclick=async()=>{
  await fetch("/api/key/clear",{method:"POST"}); refresh();
};
$("addClient").onclick=async()=>{
  const r=await fetch("/api/clients",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({client_id:$("cid").value,key:$("ckey").value})});
  const d=await r.json(); if(!r.ok){alert(d.error||"失敗");return;}
  $("ckey").value=""; refresh();};
$("toggleDebug").onclick=async()=>{
  const s=await (await fetch("/api/state")).json();
  await fetch("/api/debug",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({enabled:!s.debug})}); refresh();};
refresh(); setInterval(refresh,1000);
</script></body></html>
"""


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            # method + path + status only; bodies (key/plain) never logged
            print(f"[server-ui] {self.command} {self.path}", flush=True)

        def _send(self, code, body, content_type="application/json; charset=utf-8"):
            raw = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False))

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8"))

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._json(200, state.snapshot())
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            try:
                body = self._read_json()
            except (ValueError, UnicodeDecodeError):
                return self._json(400, {"error": "request body is not valid JSON"})
            try:
                if self.path == "/api/key":
                    return self._json(200, state.set_key(body.get("key")))
                if self.path == "/api/key/clear":
                    return self._json(200, state.clear_key())
                if self.path == "/api/clients":
                    return self._json(200, {"clients": state.upsert_client(
                        body.get("client_id"), body.get("key"), body.get("name"))})
                if self.path == "/api/clients/delete":
                    return self._json(200, {"clients": state.remove_client(body.get("client_id"))})
                if self.path == "/api/clients/enabled":
                    return self._json(200, {"clients": state.set_client_enabled(
                        body.get("client_id"), body.get("enabled"))})
                if self.path == "/api/debug":
                    return self._json(200, state.set_debug(body.get("enabled")))
                if self.path == "/api/encrypt-request":
                    env = state.encrypt_request(body.get("plain"), body.get("client_id"))
                    return self._json(200, {"envelope": env})
                if self.path == "/api/decrypt-respond":
                    plain = state.decrypt_respond(body.get("envelope"), body.get("client_id"))
                    return self._json(200, {"plain": plain})
                if self.path.startswith("/mock-api/echo"):
                    # bare envelope in, bare envelope out (external API shape);
                    # optional ?client_id= or {"client_id":..,"envelope":..}
                    cid = None
                    if "client_id=" in self.path:
                        cid = self.path.split("client_id=", 1)[1].split("&")[0]
                    env = body
                    if isinstance(body, dict) and "envelope" in body:
                        cid = body.get("client_id") or cid
                        env = body["envelope"]
                    return self._json(200, state.mock_api(env, cid))
                return self._json(404, {"error": "not found"})
            except KeyNotSet as exc:
                return self._json(409, {"error": str(exc)})
            except EnvelopeError as exc:
                return self._json(422, {"error": f"envelope error: {exc}"})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})

    return Handler


def serve(host="127.0.0.1", port=8791, state=None):
    state = state or state_from_env()
    httpd = ThreadingHTTPServer((host, port), make_handler(state))
    print(f"demo server UI: http://{host}:{port}/  "
          f"(mock API: http://{host}:{port}/mock-api/echo)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
