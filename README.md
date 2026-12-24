# relay-demo-server-app

![CI](https://github.com/cybernhl/relay-demo-server-app/actions/workflows/ci.yml/badge.svg)
Version: v0.1.0-poc

Demo server application built on the server SDK — example processing
service with prepare/response callbacks.

示意 server 應用：只用 server SDK 公開介面，示範加工服務
（prepare 加 header/簽章、process-response 改 JSON）。

## 用途
證明整合者只需寫兩個 callback：`prepare_request` 與
`process_response`（見 `app/processing.py`）。Session 建立、
媒合與傳輸都在 SDK 內部處理，應用層無感。

## 快速開始
```bash
./run.sh --check          # 本機驗證 callback，不需 SDK
python3 tests/test_smoke.py
# 正式啟動：將 relay-sdk-server checkout 加入 PYTHONPATH，
# 依 config.example.json 填設定後：
PYTHONPATH=../relay-sdk-server ./run.sh --config config.json
```
加工密鑰以環境變數 `DEMO_PROCESSING_SECRET` 提供，勿寫入 repo。

## 文件
見 [docs/](docs/)。

> PoC 轉正式規劃：[PRODUCTION-PLAN（relay-market-api 主副本）](https://github.com/cybernhl/relay-market-api/blob/main/docs/PRODUCTION-PLAN.md)，本 repo 不複製內容。

> Git 規則：動手前先 fetch / pull --rebase 同步、不開分支、不 force push，見 [docs/git-workflow.md](docs/git-workflow.md)。

## History / 變更歷史
- 2026-12-24 v0.1.0-poc：初始示意 app（加工 callback、設定範例、smoke test、CI）。
- 2026-12-24 v0.1.0-poc：README/docs 連結 PRODUCTION-PLAN 主副本（relay-market-api）。
| 2026-12-24 | v0.1.0-poc | Git 工作規則：fetch/pull 先行、不開分支（docs/git-workflow.md） |
