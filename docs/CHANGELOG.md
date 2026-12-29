# Changelog

## v0.6.0-poc (2026-12-29)
- 假裝服務「心動星球 HeartPlanet」API 規劃 + Python mock server
  （`mock_service/fake_service.py`，stdlib/in-memory）：交友+遊戲儲值同一
  帳號錢包，29 支端點（註冊/登入/OTP/refresh 輪換重用撤銷、/me、探索滑卡
  配對訊息送禮、儲值訂單冪等付款、抽卡保底、簽到、通知、檢舉、頭像）。
- Envelope ingress `POST /mock-api/fake-service?client_id=`：明碼 KV request
  {method,path,headers,query,body} 加密進、加密 KV respond
  {status,headers,body} 出，內層錯誤留在密文裡；direct REST 對照同 handler。
- 測試 hooks（X-Debug-Status/Delay/Token-Ttl）、種子帳號、/__test__/reset；
  文件 docs/fake-service-api.md；tests/test_fake_service.py 入 CI。

## v0.5.0-poc (2026-12-29)
- Python demo UI 補齊多組 clients keys（清單/fingerprint/啟停/次數/最後連線）、
  Debug 開關（關閉只記標題不記內容）、mock API 登入形狀回加密 access_token；
  encrypt/decrypt 帶 client_id，多組時不帶明確報錯；舊單組 /api/key 相容。
- `agent-start.sh` 一鍵啟動：自動接 sibling relay-sdk-server PYTHONPATH、
  未設 DEMO_CLIENT_KEYS 自動產生 demo-client-1/2 示範組寫 .agent-keys.env
  （600/gitignore、只印 fingerprint）、--cli headless、--host/--port。
- `AGENT-IMPORT.md`：AI agent 扮演 api relay server 的角色/啟動/環境變數/
  API/流程/邊界/不要做的事；實跑驗證登入全流程（加密→mock→解密拿 token）。

## 2026-12-29 流程標示更正
- 流程標示更正：server-sdk 解密 respond，Debug 可看解密內容，解密結果給 client-sdk，demo-client 看到 body 內 access_token。

## v0.4.0-poc (2026-12-29)
- 多組 clients keys 管理 UI（清單/fingerprint/啟停/次數）、Debug 內容檢視、CLI standalone（DEMO_CLIENT_KEYS）、Spring Boot 串接說明。

## v0.3.0-poc (2026-12-29)
- CMP+KMP server demo：core（envelope/ServerService）+ shared UI（設 key/啟停/log）+ app/desktop + app/androidApp，Actions cmp workflow 出 desktop-jar 與 android-apk。

## v0.2.0-poc (2026-12-29)
- key 加密 demo web UI（`./run.sh --ui`，預設 127.0.0.1:8791）：UI 設定
  key（只存記憶體、不落 repo、不印 log、只顯示 fingerprint）、加密 client
  明碼 request（`POST /api/encrypt-request`）、解密加密 respond
  （`POST /api/decrypt-respond`）、內建 mock API server
  （`POST /mock-api/echo`，同 process 持同一把 key 回加密 respond）、
  每步驟即時顯示、真 SDK facade（PYTHONPATH）偵測狀態標示（demo 內建
  鏈路與真 SDK session 分開標明）。
- `app/envelope.py`：與 client demo 共用 envelope 格式（stdlib-only
  HMAC-SHA256-CTR + encrypt-then-MAC，demo 層；非 SDK session 加密）。
- tests/test_demo_ui.py（envelope roundtrip/竄改/錯 key、未設 key 擋下、
  mock 全流程、key 不出現在狀態快照）；CI 一併跑。

## 2026-12-29 public 前整理

- README 補結構圖（core/shared/app 分層對照）、模組職責表、快速開始、文件索引；LICENSE proprietary 佔位提醒（授權待 owner 決定）
- secret 掃描（工作樹 + git history）：無真實密碼/token/私鑰，命中皆範例/測試佔位值
- transport 洩漏檢查：公開面（README/plugin/demo）維持中性用語；技術文件與程式碼內部實作細節屬內部文件，public 前由 owner 決定揭露範圍

## v0.1.0-poc (2026-12-24)

- 2026-12-24：Git 工作規則 docs/git-workflow.md（動手前 fetch/pull --rebase 同步、不開分支、禁止 force push）

- 2026-12-24：連結 PRODUCTION-PLAN 主副本（relay-market-api docs/PRODUCTION-PLAN.md），不複製內容
- 初始示意 app：加工 callback、設定範例、啟動 script、smoke test、CI。
