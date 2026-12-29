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
