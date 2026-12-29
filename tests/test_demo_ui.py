import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.demo_ui import DemoState, KeyNotSet
from app.envelope import EnvelopeError, decrypt_text, encrypt_text

KEY = "test-key-not-a-real-secret"

def test_envelope_roundtrip_and_tamper():
    env = encrypt_text(KEY, '{"action":"ping","note":"明碼"}')
    assert "ping" not in json.dumps(env)
    assert decrypt_text(KEY, env) == '{"action":"ping","note":"明碼"}'
    tampered = {**env, "ciphertext": env["ciphertext"][:-4] + "AAAA"}
    for bad_key, bad_env in ((KEY, tampered), ("wrong-key", env)):
        try:
            decrypt_text(bad_key, bad_env)
        except EnvelopeError:
            pass
        else:
            raise AssertionError("tamper/wrong key must fail authentication")

def test_state_flow_and_mock():
    state = DemoState()
    try:
        state.encrypt_request("hello")
    except KeyNotSet:
        pass
    else:
        raise AssertionError("encrypt before key set must raise KeyNotSet")
    status = state.set_key(KEY)
    assert status["key_set"] and status["fingerprint"]
    assert KEY not in json.dumps(state.snapshot())
    envelope = state.encrypt_request('{"action":"ping"}')
    respond_envelope = state.mock_api(envelope)
    plain = state.decrypt_respond(respond_envelope)
    data = json.loads(plain)
    assert data["ok"] is True and data["mock_api"] is True
    assert data["echo"] == {"action": "ping"}
    kinds = [e["kind"] for e in state.events]
    assert kinds == ["key", "encrypt", "mock", "decrypt"], kinds
    state.clear_key()
    assert state.key_status()["key_set"] is False

if __name__ == "__main__":
    test_envelope_roundtrip_and_tamper(); test_state_flow_and_mock()
    print("ok")
