# CMP+KMP Demo（Android + Desktop JVM）

結構對齊 mqtt-chat 的 core / shared / app 分層：

```
core/          KMP 邏輯（commonMain）：envelope 加解密（與 app/envelope.py
               同 wire 格式）、ServerService endpoints、純 Kotlin SHA-256/HMAC
shared/        CMP 共用 UI（commonMain）：ServerApp——設定 key、啟停 server、log
app/desktop/   Desktop JVM 入口（Compose Desktop Window）
app/androidApp/ Android 入口（ComponentActivity + setContent）
```

## 啟動
- Desktop：`./gradlew :desktop:run`（需 wrapper 時用系統 gradle 同指令；
  CI 用 Actions 編譯，本機 Gradle 依專案規則不在此環境跑）
- Android：`./gradlew :androidApp:assembleDebug`，APK 在
  `app/androidApp/build/outputs/apk/debug/`；或下載 Actions `cmp`
  workflow 的 `android-apk` artifact 直接安裝。
- Desktop artifact：Actions `cmp` workflow 的 `desktop-jar`。

## 流程（Sit key flow，server 端）
1. UI 設定一組 key（或按「產生隨機 key」；只存記憶體、只顯示 fingerprint）。
2. 按「啟動 server」（預設 port 8791）。
3. client demo 送明碼 request → 本 app 用 key 加密、密文丟回 client →
   client 自動 POST 密文到 post URL（預設本 app 內建 mock
   `POST /mock-api/echo`，模擬 API server 持同一把 key）→ 加密 respond
   拋回本 app → 用 key 解密丟回 client 顯示。每步 log 即時顯示，失敗不吞錯。
4. Android 模擬器上的 client 連 host server 用 `http://10.0.2.2:8791`；
   Desktop client 用 `http://127.0.0.1:8791`。真機同網段改 server 機器 IP。

Python 版（`./run.sh --ui`）保留，envelope 格式互通，可混搭測試。

## 多組 clients keys / Debug / CLI / Spring Boot（v0.4）
- UI 可新增多組 client（client_id + 名稱 + key，或「產生示範 clients」）；
  每個 client 用自己的 key 加解密，互不能解（core 測試驗證）。
  clients 清單顯示 fingerprint、啟用/停用、request 次數、最後連線狀態；
  key 只存記憶體、UI 不回顯。
- Debug 開關：開啟後顯示各 client 傳來的明碼 request、密文、加密/解密
  respond，方便除錯；關閉時不記錄內容。
- CLI standalone（Desktop）：`--cli --port 8791`，keys 由環境變數
  `DEMO_CLIENT_KEYS="client-a:key1,client-b:key2"` 提供（不入 repo）；
  `--debug` 印內容。Desktop jar/run 皆可帶參數。
- Spring Boot：server-sdk 本身可直接串 Spring Boot starter
  （relay-sdk-server 的 spring-boot starter，`relay.server.*` 設定），
  不必經過 demo UI；demo UI 是操作/除錯介面。

> 流程標示更正：server-sdk 解密 respond，Debug 可看解密內容，解密結果給 client-sdk，demo-client 看到 body 內 access_token。
