#!/bin/sh
# 一鍵啟動：毛毛 / AI agent 扮演 api relay 的 server 端
#   = Python server-sdk（若 sibling checkout 存在）+ demo-server UI/CLI
#     + 多組 client keys + debug + 內建 mock API
# 用法：./agent-start.sh [--cli] [--host H] [--port P]
#   --cli   headless（不印 UI 提示，仍提供同一組 HTTP API）
# 環境變數：
#   DEMO_CLIENT_KEYS="client-a:key1,client-b:key2"  多組 keys（未設自動產生示範組）
#   DEMO_DEBUG=1|0                                  debug 記錄內容開關（預設 1）
#   RELAY_SDK_SERVER_DIR=/path/to/relay-sdk-server  server-sdk 位置（預設 ../relay-sdk-server）
# 未設 DEMO_CLIENT_KEYS 時：產生 demo-client-1/2 隨機 key，寫入本機
# .agent-keys.env（chmod 600、已 gitignore），只印 fingerprint 不印 key 值。
set -eu
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "需要 python3（3.10+，stdlib only，無需 pip install）" >&2; exit 1; }

SDK_DIR="${RELAY_SDK_SERVER_DIR:-../relay-sdk-server}"
if [ -d "$SDK_DIR/relay_sdk_server" ]; then
  PYTHONPATH="$(cd "$SDK_DIR" && pwd)${PYTHONPATH:+:$PYTHONPATH}"
  export PYTHONPATH
  echo "[agent] server-sdk: $SDK_DIR（PYTHONPATH 已設，UI 會顯示 facade 偵測狀態）"
else
  echo "[agent] 未找到 server-sdk checkout（$SDK_DIR）：demo 鏈路照常跑，UI 標示 SDK 未偵測"
  echo "[agent] 要接真 SDK：git clone relay-sdk-server 到 sibling 目錄，或設 RELAY_SDK_SERVER_DIR"
fi

if [ -z "${DEMO_CLIENT_KEYS:-}" ]; then
  if [ -f .agent-keys.env ]; then
    . ./.agent-keys.env
    echo "[agent] 沿用 .agent-keys.env 的示範 client keys（刪掉該檔可重新產生）"
  else
    python3 - <<'PY'
import secrets, pathlib
pairs = [f"demo-client-{i}:{secrets.token_urlsafe(24)}" for i in (1, 2)]
pathlib.Path(".agent-keys.env").write_text(
    "# 本機示範 keys，勿 commit、勿外傳；刪檔即重新產生\n"
    "DEMO_CLIENT_KEYS='" + ",".join(pairs) + "'\nexport DEMO_CLIENT_KEYS\n")
PY
    chmod 600 .agent-keys.env
    . ./.agent-keys.env
    echo "[agent] 已產生 demo-client-1/2 示範 keys → .agent-keys.env（600，gitignore）"
    echo "[agent] client 端要用同一組：把該檔的 DEMO_CLIENT_KEYS 值給 client 設定，勿貼到公開處"
  fi
fi
export DEMO_DEBUG="${DEMO_DEBUG:-1}"

CLI=0; HOST=127.0.0.1; PORT=8791
while [ $# -gt 0 ]; do
  case "$1" in
    --cli) CLI=1 ;;
    --host) HOST="$2"; shift ;;
    --port) PORT="$2"; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
  shift
done

echo "[agent] 角色：api relay server（加密 request / 解密 respond / mock API）"
[ "$CLI" = 0 ] && echo "[agent] UI: http://$HOST:$PORT/   mock API: http://$HOST:$PORT/mock-api/echo"
echo "[agent] clients/debug 狀態: GET http://$HOST:$PORT/api/state（只回 fingerprint）"
exec python3 -m app.main --ui --host "$HOST" --port "$PORT"
