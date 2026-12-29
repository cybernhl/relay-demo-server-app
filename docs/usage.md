# 使用說明

## key 加密 demo UI（Sit 流程）
`./run.sh --ui` 開 http://127.0.0.1:8791/（`--host`/`--port` 可改）：

1. 設定一組 key：只存 process 記憶體，不落 repo、不印 log、不經任何
   endpoint 回傳；頁面顯示 fingerprint（SHA-256 前 8 碼）與長度確認。
   可隨時清除；未設定時 client 送出會收到 409 與明確提示。
2. client demo（relay-demo-client-app，8792）送明碼 request 到
   `POST /api/encrypt-request`，本頁用 key 加密回 envelope 密文。
3. client 自動把密文 POST 到其 post URL。預設 mock API server
   `POST /mock-api/echo`（本頁同 process，持有同一把 key：解密 request、
   組 respond、加密回傳，bare envelope 進出）。Sit 實測改成內部可用
   網址時，該 API server 需以同一把 key 支援 `app/envelope.py` 格式：
   `{"v":1,"alg":"hmac-sha256-ctr-etm","nonce":b64,"ciphertext":b64,"tag":b64}`，
   回應同格式（或 `{"envelope":{...}}`）。
4. client 把加密 respond 拋到 `POST /api/decrypt-respond`，本頁解密
   回明碼，client UI 顯示。每步驟在本頁即時列表顯示。

加密構造（demo 層、stdlib-only）：key 經 SHA-256 + HMAC 領域分離衍生
enc/mac key，HMAC-SHA256 counter-mode keystream，encrypt-then-MAC，
驗證失敗（錯 key/竄改）回 422 明確錯誤。非 SDK session 加密（SDK core
內部為 X25519 + HKDF + ChaCha20-Poly1305）；正式使用前應換該原語。

鏈路標示：與 client demo 之間是 demo 內建本機 HTTP 鏈路。真 server SDK
facade（`relay_sdk_server.sdk.RelayServerSdk`，PYTHONPATH 現況）頁面會
偵測並顯示；媒合 session 需 marketplace config，本頁不啟動。

## 加工 callback（原示意）
整合者只寫 `app/processing.py` 的兩個 callback。`prepare_request` 收到
KV 形式請求、回傳加工後請求；`process_response` 收到回應、回傳加工後
回應。啟動與設定見 README。
