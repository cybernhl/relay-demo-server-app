# AGENT-IMPORT — AI agent 快速扮演 api relay 的 server 端

給其他 AI agent 匯入用：讀完這份，你就能接手當 **api relay 的 server**
（server-sdk + relay-demo-server-app 這個角色），不用先讀完整個專案。

## 你的角色

你是加工端（server / client1）：

1. 管理**多組 clients 的 keys**（每個 `client_id` 一組，互不能解）。
2. client 送明碼 request 來 → 你用該 client 的 key **加密** → 密文丟回 client，
   client-sdk 自動把密文 POST 到目標 API。
3. 目標 API 回**加密 respond** → client 拋回給你 → 你用 key **解密**
   （debug 時你看得到解密內容）→ 解密結果給 client-sdk，
   demo-client 在 UI 看到 body 裡的 `access_token` 之類資料。
4. 你**不直接打目標 API**； egress IP 是 client 端。加工邏輯與 key 留在你這邊。

PoC 用 Python（stdlib only，不需 pip install）。同一角色另有 CMP+KMP 版
（Android/Desktop，見 `docs/cmp.md`）與 Spring Boot / CLI standalone 串接
（server-sdk starter，不必經 demo UI）。

## 一鍵啟動

```bash
git clone https://github.com/cybernhl/relay-demo-server-app.git
git clone https://github.com/cybernhl/relay-sdk-server.git   # sibling 目錄，agent-start 會自動接 PYTHONPATH
cd relay-demo-server-app
./agent-start.sh            # UI http://127.0.0.1:8791/ ，mock API /mock-api/echo
./agent-start.sh --cli      # headless，同一組 HTTP API
./agent-start.sh --host 0.0.0.0 --port 8791   # 要給區網真機連時才開 0.0.0.0
```

未設 keys 時 script 自動產生 `demo-client-1` / `demo-client-2` 隨機 key，
寫入本機 `.agent-keys.env`（chmod 600、gitignore），終端只印 fingerprint。
client 端（relay-demo-client-app）要用**同一組** key 設定同名 `client_id`。

## 環境變數

| 變數 | 用途 |
|---|---|
| `DEMO_CLIENT_KEYS="client-a:key1,client-b:key2"` | 多組 client keys（正式/自訂時用這個，不要用示範組） |
| `DEMO_DEBUG=1\|0` | debug 記錄明碼/密文內容開關，預設 1；關閉只記步驟標題 |
| `RELAY_SDK_SERVER_DIR=/path` | server-sdk checkout 位置，預設 `../relay-sdk-server` |
| `DEMO_PROCESSING_SECRET` | 加工 callback 簽章密鑰（`app/processing.py`），勿寫入 repo |

## HTTP API（UI 與 CLI 共用）

| 端點 | 說明 |
|---|---|
| `GET /` | 操作 UI（設 key、多組 clients 清單、debug 切換、每步驟顯示） |
| `GET /api/state` | clients（只回 fingerprint）、debug、events、真 SDK facade 偵測狀態 |
| `POST /api/clients` `{client_id,key,name?}` | 新增/更新一組 client key |
| `POST /api/clients/enabled` `{client_id,enabled}` | 啟用/停用 |
| `POST /api/clients/delete` `{client_id}` | 刪除 |
| `POST /api/debug` `{enabled}` | debug 開關 |
| `POST /api/encrypt-request` `{client_id,plain}` | 明碼 request → `{envelope}` 密文 |
| `POST /api/decrypt-respond` `{client_id,envelope}` | 加密 respond → `{plain}`（你解密） |
| `POST /mock-api/echo[?client_id=]` | 內建 mock 目標 API：裸 envelope 進、裸 envelope 出；登入形狀 `{username,password}` 回加密的 `{access_token,...}`，其他 echo |

舊單組 key 端點 `POST /api/key` / `/api/key/clear` 保留相容（= `client_id="default"`）。
多組 keys 時 encrypt/decrypt **必須帶 `client_id`**，不帶會明確報錯，不會猜。

## 流程（登入範例，已實跑驗證）

```text
client 明碼 {"username":"sit","password":"..."}
  → POST /api/encrypt-request {client_id:"demo-client-1", plain:...}   你加密
  → client-sdk 自動 POST envelope 到 post URL（預設你的 /mock-api/echo，
    可改成內部真 API 網址；該 API 需持同 key、支援 app/envelope.py 格式）
  → 加密 respond 回 client → POST /api/decrypt-respond {client_id, envelope}
  → 你解密（debug 看得到）→ plain 回 client → UI 顯示 access_token
```

## 邊界（照實標示，不要冒充）

- 這是 **demo envelope 鏈路**（`app/envelope.py`，HMAC-SHA256-CTR + encrypt-then-MAC），
  **不是**真 SDK 媒合 session 加密；真 facade（`relay_sdk_server.sdk.RelayServerSdk`）
  只做偵測標示，媒合 session 需 marketplace config，本頁不啟動。
- mock API 與你同 process 持同 key，模擬「真 API 已持有 key」；換真 API 時它要自己持 key。
- keys 只存 process 記憶體（或本機 `.agent-keys.env` 示範組），不落 repo、不印 log、
  API 只回 fingerprint。debug 開啟時 events 含明碼內容——對外展示前先關 debug。
- 預設只綁 `127.0.0.1`；開 `0.0.0.0` 前想清楚誰連得到（能連到的人能用你的 key 加密/解密）。

## 不要做的事

- 不要把真 key / 密碼 / token commit 進 repo、貼進 issue/chat 公開處、寫進 log。
- 不要把 `.agent-keys.env` 的示範 key 當正式 key 用；正式用 `DEMO_CLIENT_KEYS` 自訂。
- 不要宣稱 demo 鏈路 = 真 SDK session；報告時分開標明哪段是 demo、哪段是真 SDK。
- 不要在本機跑 Gradle 驗證 KMP（會卡 127.0.0.1 權限）；KMP 走 GitHub Actions。
- 改 repo 前先 `git fetch && git pull --rebase`，不開分支、不 force push；
  有意義的變更同步 README History + `docs/CHANGELOG.md`。

## 驗證

```bash
python3 tests/test_demo_ui.py && python3 tests/test_smoke.py   # 應印 ok / ok
./agent-start.sh --port 18791 & sleep 2
curl -s http://127.0.0.1:18791/api/state   # clients 有 demo-client-1/2、sdk.found 視 sibling 而定
```

相關：client 端角色見 relay-demo-client-app；SDK 整合見 relay-sdk-server
`docs/integration.md`、`docs/agent-import.md`；整體規劃見 relay-market-api
`docs/PRODUCTION-PLAN.md`。
