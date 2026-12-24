"""Example processing callbacks (application level).

Integrators only write these two functions. Session setup,
matching and transport are handled inside the SDK.
"""
import hashlib, hmac, json, os

SECRET = os.environ.get("DEMO_PROCESSING_SECRET", "demo-secret-change-me").encode()

def prepare_request(request: dict) -> dict:
    """Add headers and a signature to the outgoing request (KV form)."""
    headers = dict(request.get("headers") or {})
    headers["X-Demo-Processed"] = "1"
    body = request.get("body") or ""
    sig = hmac.new(SECRET, f"{request.get('method','GET')}\n{request.get('url','')}\n{body}".encode(),
                   hashlib.sha256).hexdigest()
    headers["X-Demo-Signature"] = sig
    return {**request, "headers": headers}

def process_response(response: dict) -> dict:
    """Annotate the JSON response before it reaches the caller."""
    headers = dict(response.get("headers") or {})
    headers["X-Demo-Response-Processed"] = "1"
    body = response.get("body") or ""
    try:
        data = json.loads(body)
        if isinstance(data, dict):
            data["demo_processed"] = True
            body = json.dumps(data)
    except (ValueError, TypeError):
        pass
    return {**response, "headers": headers, "body": body}
