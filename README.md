# relay-demo-server-app

![CI](https://github.com/cybernhl/relay-demo-server-app/actions/workflows/ci.yml/badge.svg)
Version: v0.5.0-poc

Demo server application built on the server SDK — example processing
service with prepare/response callbacks.

示意 server 應用：只用 server SDK 公開介面，示範加工服務
（prepare 加 header/簽章、process-response 改 JSON）。

## 用途
證明整合者只需寫兩個 callback：`prepare_request` 與
`process_response`（見 `app/processing.py`）。Session 建立、
媒合與傳輸都在 SDK 內部處理，應用層無感。

## 結構（對照 core / shared / app 分層）

本 repo 是 **app 層（示意應用）**：只用 server SDK 公開介面，不碰 core 內部。

```
relay-demo-server-app/
├── app/
│   ├── processing.py   加工 callback 範例（整合者要寫的部分）
│   ├── demo_ui.py      key 加密 demo web UI + mock API server
│   ├── envelope.py     demo 密文 envelope 加解密
│   └── main.py         啟動入口（載入設定、掛 SDK）
├── config.example.json 設定範例（真值與密鑰不入 repo）
├── run.sh              啟動腳本（--check 本機驗證 callback）
├── docs/               使用說明與變更歷史
└── tests/              smoke test
```

| 模組 | 職責 |
|---|---|
| `app/processing.py` | `prepare_request` / `process_response` 兩個 callback |
| `app/main.py` | 組裝：讀設定、建立 SDK、啟動 session 等待 |
| `app/demo_ui.py` / `envelope.py` | key 加密 demo UI（key 只在記憶體）與密文 envelope |
| `run.sh` | 一鍵啟動/檢查；正式啟動需 server SDK 在 PYTHONPATH |

## 快速開始：AI agent 一鍵扮演 server（Python PoC）
```bash
./agent-start.sh          # server-sdk(sibling 自動接) + UI/CLI + 多組 client keys + debug + mock API
./agent-start.sh --cli    # headless
```
其他 AI agent 匯入說明（角色/環境變數/API/流程/邊界/不要做的事）：[AGENT-IMPORT.md](AGENT-IMPORT.md)。

## 快速開始：key 加密 demo UI（Sit 流程）
```bash
./run.sh --ui             # http://127.0.0.1:8791/（--host/--port 可改）
```
1. 在本頁設定一組 key（只存 process 記憶體，不落 repo、不印 log、不回傳；
   頁面只顯示 fingerprint 確認用的是同一把）。
2. 到 client demo UI（relay-demo-client-app `./run.sh --ui`，8792）送明碼 request。
3. 本頁用 key 加密、密文丟回 client；client 自動把密文 POST 到它的 post URL
   （預設本頁內建 mock API server `POST /mock-api/echo`，與本頁同 process、
   模擬真 API server 已持有同一把 key；實測改內部網址時，該 API 需支援
   `app/envelope.py` 的 envelope 格式）。
4. API server 回加密 respond，client 拋回本頁，本頁用 key 解密丟回 client 顯示。
每步驟（明碼→密文→mock 處理→加密 respond→解密）在本頁即時顯示。

鏈路標示：與 client demo 之間是 demo 內建本機 HTTP 鏈路；真 server SDK
facade（`relay_sdk_server.sdk.RelayServerSdk`，PYTHONPATH 指向
relay-sdk-server checkout）會在頁面顯示偵測狀態，但媒合 session 需
marketplace config，本頁不啟動。

## 其他
```bash
./run.sh --check          # 本機驗證 callback，不需 SDK
python3 tests/test_smoke.py && python3 tests/test_demo_ui.py
# 正式啟動真 SDK：將 relay-sdk-server checkout 加入 PYTHONPATH，
# 依 config.example.json 填設定後：
PYTHONPATH=../relay-sdk-server ./run.sh --config config.json
```
加工密鑰以環境變數 `DEMO_PROCESSING_SECRET` 提供，勿寫入 repo。

## 快速開始：CMP+KMP app（Android + Desktop JVM）
core / shared / app 分層（對齊 chat 專案）：`core/` KMP 邏輯、`shared/` CMP 共用 UI、`app/desktop/` Desktop 入口、`app/androidApp/` Android 入口。Desktop `./gradlew :desktop:run`；Android APK 下載 Actions `cmp` workflow 的 `android-apk` artifact（或 `:androidApp:assembleDebug`）。詳見 [docs/cmp.md](docs/cmp.md)。

## 文件索引

- [AGENT-IMPORT.md](AGENT-IMPORT.md)：AI agent 快速扮演 server 端
- [docs/README.md](docs/README.md)：文件總索引
- [docs/usage.md](docs/usage.md)：使用說明
- [docs/CHANGELOG.md](docs/CHANGELOG.md)：變更歷史

> PoC 轉正式規劃：[PRODUCTION-PLAN（relay-market-api 主副本）](https://github.com/cybernhl/relay-market-api/blob/main/docs/PRODUCTION-PLAN.md)，本 repo 不複製內容。

> Git 規則：動手前先 fetch / pull --rebase 同步、不開分支、不 force push，見 [docs/git-workflow.md](docs/git-workflow.md)。

> 授權：`LICENSE` 目前為 proprietary 佔位（All rights reserved），正式授權方式待 owner 決定；public 前須先定版，勿逕行套用開源授權。

## History / 變更歷史
- 2026-12-24 v0.1.0-poc：初始示意 app（加工 callback、設定範例、smoke test、CI）。
- 2026-12-24 v0.1.0-poc：README/docs 連結 PRODUCTION-PLAN 主副本（relay-market-api）。
| 2026-12-24 | v0.1.0-poc | Git 工作規則：fetch/pull 先行、不開分支（docs/git-workflow.md） |
- 2026-12-29 v0.1.0-poc：public 前整理：README 結構圖/職責表/文件索引、LICENSE 佔位提醒；secret 與 transport 洩漏掃描。
| 2026-12-29 | v0.2.0-poc | key 加密 demo web UI：設定 key（記憶體 only）、加密 client 明碼 request、解密加密 respond、內建 mock API server、每步驟即時顯示、真 SDK facade 偵測標示 |
| 2026-12-29 | v0.3.0-poc | CMP+KMP server demo：core（envelope/ServerService）+ shared UI（設 key/啟停/log）+ app/desktop + app/androidApp，Actions cmp workflow 出 desktop-jar 與 android-apk（docs/cmp.md） |
| 2026-12-29 | v0.4.0-poc | 多組 clients keys 管理 UI（清單/fingerprint/啟停/次數）、Debug 內容檢視、CLI standalone（DEMO_CLIENT_KEYS）、Spring Boot 串接說明 |
| 2026-12-29 | v0.5.0-poc | Python 多組 client keys/debug/mock 登入 token + agent-start.sh 一鍵啟動 + AGENT-IMPORT.md（AI agent 扮演 server） |
| 2026-12-29 | v0.6.0-poc | 假裝服務 API 規劃+Python mock（心動星球：交友+遊戲儲值 29 端點、token/refresh/OTP、envelope ingress 加密 respond、測試 hooks，docs/fake-service-api.md） |
