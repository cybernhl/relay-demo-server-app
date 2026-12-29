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
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.envelope import EnvelopeError, decrypt_text, encrypt_text, key_fingerprint


class KeyNotSet(RuntimeError):
    pass


class DemoState:
    """In-memory key + step events shown in the UI."""

    def __init__(self):
        self._lock = threading.Lock()
        self._key = None
        self.events = []

    def _event(self, kind, title, payload=""):
        with self._lock:
            self.events.append({
                "time": time.strftime("%H:%M:%S"),
                "kind": kind, "title": title,
                "payload": str(payload)[:2000],
            })
            del self.events[:-100]

    def set_key(self, key):
        if not isinstance(key, str) or not key:
            raise ValueError("key must be a non-empty string")
        with self._lock:
            self._key = key
        self._event("key", "key 已設定（只存記憶體，不落 repo、不印 log）",
                    f"fingerprint={key_fingerprint(key)} length={len(key)}")
        return self.key_status()

    def clear_key(self):
        with self._lock:
            self._key = None
        self._event("key", "key 已清除")
        return self.key_status()

    def key_status(self):
        with self._lock:
            key = self._key
        if key is None:
            return {"key_set": False, "fingerprint": None, "key_length": 0}
        return {"key_set": True, "fingerprint": key_fingerprint(key),
                "key_length": len(key)}

    def _require_key(self):
        with self._lock:
            key = self._key
        if key is None:
            raise KeyNotSet("server 尚未設定 key：請先在 server UI 設定一組 key")
        return key

    def encrypt_request(self, plain):
        if not isinstance(plain, str) or plain == "":
            raise ValueError("plain request must be a non-empty string")
        key = self._require_key()
        envelope = encrypt_text(key, plain)
        self._event("encrypt", "收到 client 明碼 request → 用 key 加密，密文丟回 client",
                    json.dumps({"plain": plain, "envelope": envelope},
                               ensure_ascii=False, indent=2))
        return envelope

    def decrypt_respond(self, envelope):
        key = self._require_key()
        plain = decrypt_text(key, envelope)
        self._event("decrypt", "收到 client 拋來的加密 respond → 用 key 解密，丟回 client",
                    json.dumps({"envelope": envelope, "plain": plain},
                               ensure_ascii=False, indent=2))
        return plain

    def mock_api(self, envelope):
        """Mock target API server: holds the same key (same process),
        decrypts the request, builds a respond, encrypts it back.
        A real internal API server must do the same with the same
        envelope format (see app/envelope.py)."""
        key = self._require_key()
        plain = decrypt_text(key, envelope)
        try:
            echo = json.loads(plain)
        except ValueError:
            echo = plain
        respond = {"ok": True, "mock_api": True, "echo": echo,
                   "respond_time": time.strftime("%Y-%m-%d %H:%M:%S")}
        respond_plain = json.dumps(respond, ensure_ascii=False)
        respond_envelope = encrypt_text(key, respond_plain)
        self._event("mock", "mock API server 收到密文 → 解密處理 → 回加密 respond",
                    json.dumps({"request_plain": plain,
                                "respond_plain": respond_plain,
                                "respond_envelope": respond_envelope},
                               ensure_ascii=False, indent=2))
        return respond_envelope

    def snapshot(self):
        with self._lock:
            events = list(self.events)
        return {**self.key_status(), "events": events, "sdk": sdk_status()}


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
                if self.path == "/api/encrypt-request":
                    env = state.encrypt_request(body.get("plain"))
                    return self._json(200, {"envelope": env})
                if self.path == "/api/decrypt-respond":
                    plain = state.decrypt_respond(body.get("envelope"))
                    return self._json(200, {"plain": plain})
                if self.path == "/mock-api/echo":
                    # bare envelope in, bare envelope out (external API shape)
                    return self._json(200, state.mock_api(body))
                return self._json(404, {"error": "not found"})
            except KeyNotSet as exc:
                return self._json(409, {"error": str(exc)})
            except EnvelopeError as exc:
                return self._json(422, {"error": f"envelope error: {exc}"})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})

    return Handler


def serve(host="127.0.0.1", port=8791, state=None):
    state = state or DemoState()
    httpd = ThreadingHTTPServer((host, port), make_handler(state))
    print(f"demo server UI: http://{host}:{port}/  "
          f"(mock API: http://{host}:{port}/mock-api/echo)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
