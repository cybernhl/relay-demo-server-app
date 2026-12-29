"""Demo server application: wires processing callbacks into the SDK.

Requires the server SDK on PYTHONPATH (see README). Without it,
--check only validates the callbacks locally.
"""
import argparse, json, sys
from app.processing import prepare_request, process_response

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="validate callbacks only")
    ap.add_argument("--config", default="config.example.json")
    ap.add_argument("--ui", action="store_true",
                    help="serve the key-encryption demo web UI + mock API server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8791)
    args = ap.parse_args()
    if args.ui:
        from app.demo_ui import serve
        return serve(args.host, args.port)
    if args.check:
        req = prepare_request({"method": "GET", "url": "https://api.example.com/v1/ping", "headers": {}, "body": ""})
        resp = process_response({"status": 200, "headers": {}, "body": json.dumps({"ok": True})})
        print("prepare headers:", sorted(req["headers"]))
        print("response body:", resp["body"])
        return 0
    try:
        from relay_sdk_server.sdk import RelayServerSdk
    except ImportError:
        print("Server SDK not found. Set PYTHONPATH to the relay-sdk-server checkout (see README).")
        return 2
    cfg = json.load(open(args.config))
    sdk = RelayServerSdk(cfg["sdk"], cfg["identity"]).start()
    print("demo server started; session_ready =", sdk.session_ready)
    return 0

if __name__ == "__main__":
    sys.exit(main())
