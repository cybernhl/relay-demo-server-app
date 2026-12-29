# 假裝服務 API 規劃 — 心動星球 HeartPlanet（交友 + 遊戲儲值）

Sit 2026-12-29（issue #24）：假裝一個服務，思考一整套 API
（帳密明碼後加密 → token → header 帶 token 查個人資訊 → …），多一點，
明天模擬測試用；先用 Python 做 api respond mock server。

本文件是規劃 + 已實作 mock 的對照。mock 在 `mock_service/fake_service.py`
（stdlib only、in-memory、重啟即重置），demo-client 場景在
relay-demo-client-app `app/fake_scenarios.py` + `scripts/simulate_fake_service.py`。

## 服務設定（為什麼交友+儲值同一帳號）

一個 app 兩條線共用帳號與錢包，流程才會互相咬合、值得模擬：

- **交友線**：探索卡片、滑卡配對、聊天訊息、送禮（扣金幣）
- **遊戲線**：儲值買金幣/寶石/VIP、抽卡（扣寶石）、簽到、排行榜
- **共用**：註冊/登入/OTP、token、個人檔案、錢包+帳本、通知、檢舉、頭像上傳

金幣不夠送禮 → 去儲值 → 付款成功入帳 → 回來送禮，是明天的主線劇情。

## 啟動

```bash
cd relay-demo-server-app
DEMO_CLIENT_KEYS="demo-client-1:<key>,demo-client-2:<key>" \
  python3 -m mock_service.fake_service --port 8793
# direct REST 對照：  curl http://127.0.0.1:8793/
# envelope ingress：  POST http://127.0.0.1:8793/mock-api/fake-service?client_id=demo-client-1
# 重置種子資料：      POST /__test__/reset
```

key 要與 demo-server（8791）同一組：server-sdk 用它加密 request、
mock 持有同一把 key 解密並加密 respond、server-sdk 再解密。
未設 key 時 direct REST 仍可用，envelope ingress 回 503
`mock_key_not_configured`。

種子帳號（假資料，僅供模擬）：`demo` / `demo-pass-123`（金幣 1200、寶石 300）、
`player2` / `demo-pass-456`（金幣 80、寶石 10，測餘額不足）。

## 兩種入口、同一套 handler

| 入口 | 用途 | 形狀 |
|---|---|---|
| Direct REST `/api/v1/...` | curl 對照、除錯 | 明碼 JSON、真 HTTP status |
| Envelope ingress `POST /mock-api/fake-service?client_id=` | relay 模擬主線 | 裸 envelope 進、裸 envelope 出 |

### 加密 respond 形狀（relay 主線）

明碼 request 是 **KV request 物件**（header/query 用 pair 陣列保留順序與重複，
與 relay KV 規範一致），整包被 server-sdk 用 client key 加密成 envelope
（`app/envelope.py` 格式），client-sdk 自動 POST 密文到 ingress：

```json
{"method": "GET", "path": "/api/v1/me",
 "headers": [["Authorization", "Bearer at_..."]],
 "query": [["limit", "20"]],
 "body": {}}
```

mock 解密 → 依 method/path 分派 → respond 明碼也是 KV 形狀，再加密回傳：

```json
{"status": 200,
 "headers": [["Content-Type", "application/json; charset=utf-8"],
             ["X-Client-Id", "demo-client-1"]],
 "body": {"ok": true, "data": {...}, "request_id": "req_...",
          "server_time": "2026-12-29T..."}}
```

要點：

- **path 與 token 都在密文裡**，外面只看得到一坨 envelope 打到固定 ingress。
- **內層錯誤（401/402/409/429…）留在加密 respond 的 `status`/`body` 裡**，
  ingress 傳輸層只要 envelope 解得開就回 200；client 拋回 server-sdk 解密後
  才看到錯誤碼，不會在傳輸層被吞掉或誤判。
- envelope 解不開（錯 key/竄改）→ 傳輸層 422 `envelope_undecryptable`，
  只回錯誤碼不洩細節；未知 `client_id` → 404 `unknown_client`。
- 相容舊形狀：明碼直接是 `{"username": ..., "password": ...}` 時視為登入。
- 明碼不是 KV 物件 → 內層 400 `bad_inner_request`（加密回傳）。

## 回應與錯誤形狀（內層 body）

成功：`{"ok": true, "data": {...}, "request_id": "...", "server_time": "..."}`
失敗：`{"ok": false, "error": {"code": "...", "message": "...",
"retryable": false, "details": {...}}, "request_id": "...", ...}`

錯誤碼是分類過的（不靜默吞錯）：`validation_failed`、`invalid_credentials`、
`login_locked`、`token_missing` / `token_invalid` / `token_expired`、
`refresh_invalid` / `refresh_reused`、`otp_invalid` / `otp_expired`、
`insufficient_coins` / `insufficient_gems` / `insufficient_super_likes`、
`payment_declined`、`already_checked_in`、`cursor_invalid`、
`duplicate_header`、`not_found` / `method_not_allowed` 等。

## Token 流程

```text
明碼帳密 ──server-sdk 加密──▶ client 自動 POST 密文 ──▶ mock 解密驗帳密
  ◀── 加密 respond {access_token, refresh_token, expires_in, user}
server-sdk 解密 ──▶ client UI 看到 access_token
之後每支 API：明碼 KV 的 headers 帶 ["Authorization", "Bearer <access_token>"]
access 過期（401 token_expired, retryable）→ POST /auth/refresh 換新一組
refresh 每次輪換；舊 refresh 被重用 → 整組 family 撤銷（refresh_reused）
logout → access + 同 family refresh 一併撤銷
```

- access 預設 3600 秒（`FAKE_ACCESS_TTL` 可調）；測試 hook header
  `X-Debug-Token-Ttl: 2` 可拿 2 秒 token 測過期（見下方 hooks）。
- 登入連續失敗 5 次鎖 60 秒（429 `login_locked` + `retry_after_seconds`）。
- OTP：`POST /auth/otp/request` 後固定碼 `123456`（假裝服務，正式不會回傳），
  5 分鐘有效、錯 5 次鎖；驗證成功自動建手機帳號並發 token。
- 重複 Authorization header → 400 `duplicate_header`（怪異 header 案例）。

## 端點清單（29 支）

### 帳號 / token

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/v1/config/app` | 版本/功能開關/維護旗標（免登入，app 啟動第一支） |
| POST | `/api/v1/auth/register` | 註冊（帳號重複 409、密碼 <8 碼 400），回 token+檔案 |
| POST | `/api/v1/auth/login` | 帳密登入（可帶 `device`），回 access/refresh token |
| POST | `/api/v1/auth/otp/request` | 手機驗證碼申請 |
| POST | `/api/v1/auth/otp/verify` | 驗證碼登入 |
| POST | `/api/v1/auth/refresh` | refresh 輪換換新 token |
| POST | `/api/v1/auth/logout` | 登出撤銷 token family |
| GET | `/api/v1/me` | header 帶 token 查個人資訊（交友+遊戲檔案、餘額） |
| PATCH | `/api/v1/me` | 改暱稱/自介/城市/tags（長度與型別驗證） |
| GET | `/api/v1/me/wallet` | 金幣/寶石/愛心 + 最近 20 筆帳本 |

### 交友

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/v1/dating/discover?limit=&cursor=` | 探索卡片（cursor 分頁，壞 cursor 400） |
| POST | `/api/v1/dating/swipe` | like/pass/superlike；對方也喜歡你 → 配對 |
| GET | `/api/v1/dating/matches` | 配對清單 |
| GET | `/api/v1/dating/matches/{match_id}/messages` | 聊天紀錄（分頁） |
| POST | `/api/v1/dating/matches/{match_id}/messages` | 送訊息（≤1000 字） |
| GET | `/api/v1/dating/gifts` | 禮物目錄 |
| POST | `/api/v1/dating/gifts/send` | 送禮扣金幣（不足 402 附 need/have） |

### 遊戲 / 儲值

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/v1/game/catalog` | 儲值方案（金幣/寶石/VIP 月卡，TWD） |
| POST | `/api/v1/game/topup/orders` | 建訂單（`idempotency_key` 防重複建單） |
| GET | `/api/v1/game/topup/orders/{order_id}` | 查訂單 |
| POST | `/api/v1/game/topup/orders/{order_id}/pay` | 付款（`tok_fake_ok` 成功入帳、`tok_fake_decline` 402；重付不重複入帳） |
| POST | `/api/v1/game/gacha/draw` | 抽卡 1/10 連（扣寶石、保底 pity、結果可重現） |
| POST | `/api/v1/game/checkin` | 每日簽到（連續天數獎勵、同日重簽 409） |
| GET | `/api/v1/game/leaderboard?scope=` | 排行榜 |

### 共用

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/v1/notifications` | 通知清單（分頁） |
| POST | `/api/v1/notifications/{id}/read` | 標已讀 |
| POST | `/api/v1/reports` | 檢舉（target_type/target_id/reason） |
| POST | `/api/v1/uploads/avatar/presign` | 頭像上傳 presign（假 URL，不真上傳） |
| POST | `/api/v1/uploads/avatar/complete` | 完成換頭像 |

## 測試 hooks（明天模擬怪異狀況用）

`FAKE_DEBUG_HOOKS=1`（預設開，正式形狀應關）時，內層 KV headers 可帶：

| Header | 效果 |
|---|---|
| `X-Debug-Status: 429\|500\|503` | 強制該錯誤（429 附 retry_after） |
| `X-Debug-Delay-Ms: 2000` | 延遲回應（上限 5000ms，測逾時） |
| `X-Debug-Token-Ttl: 2` | 登入發 2 秒 token（測過期→refresh） |

其他內建怪異點：unicode/emoji 暱稱與訊息、空自介、cursor 分頁與壞 cursor、
餘額不足 402、付款拒絕與重付冪等、refresh 重用撤銷、簽到重複 409、
重複 Authorization header、未知路徑 404 / 方法不對 405、body 上限 256KB（413）。

## 明天模擬劇本（demo-client 已接）

relay-demo-client-app `scripts/simulate_fake_service.py` 依序跑 24 步，
每步都是「明碼 KV → server-sdk 加密 → client 自動 POST 密文到 ingress →
加密 respond → server-sdk 解密 → 擷取 token/餘額供下一步」：

config → 錯密碼登入（預期 401）→ 正確登入拿 token → 查 /me →
改暱稱 → 錢包 → 探索 → 滑卡配對 → 送訊息 → 禮物目錄 → 送禮 →
儲值目錄 → 建訂單 → 付款拒絕（預期 402）→ 付款成功入帳 →
抽卡十連 → 簽到 → 通知 → refresh 換 token → 用新 token 查 /me → 登出。

```bash
# 先起 demo-server（8791，設好 demo-client-1 的 key）與本 mock（8793，同組 key）
cd relay-demo-client-app
python3 scripts/simulate_fake_service.py --client-id demo-client-1
```

## 邊界（照實標示）

- 假裝服務：種子帳號/OTP 固定碼/假金流 token 都是示範值，**不是**真服務；
  密碼只存 hash 示範，狀態 in-memory，重啟即重置。
- envelope 是 demo 層（HMAC-CTR+MAC），不是真 SDK 媒合 session 加密；
  明天模擬的是「明碼→加密→自動打→加密 respond→解密」這條鏈的 API 形狀，
  真 session 仍需 marketplace config。
- mock 與 demo-server 同持 client key，模擬「真 API 已持有 key」；
  換真 API 時它要自己持 key。key 只經環境變數進來，不寫 repo、不印 log。
- 預設只綁 127.0.0.1；開 0.0.0.0 前想清楚誰連得到。
