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


def test_multi_client_keys_debug_and_login():
    import os
    from app.demo_ui import state_from_env
    os.environ["DEMO_CLIENT_KEYS"] = "client-a:key-a-test,client-b:key-b-test"
    os.environ["DEMO_DEBUG"] = "1"
    st = state_from_env()
    clients = st.list_clients()
    assert [c["client_id"] for c in clients] == ["client-a", "client-b"]
    assert "key-a-test" not in json.dumps(st.snapshot())
    # login flow per client; keys isolated
    env = st.encrypt_request('{"username":"sit","password":"pw"}', "client-a")
    resp_env = st.mock_api(env)  # no id: trial-decrypt finds client-a
    plain = json.loads(st.decrypt_respond(resp_env, "client-a"))
    assert plain["access_token"].startswith("demo-") and plain["username"] == "sit"
    assert "pw" not in json.dumps(plain)
    try:
        st.decrypt_respond(resp_env, "client-b")
    except EnvelopeError:
        pass
    else:
        raise AssertionError("client-b key must not decrypt client-a respond")
    # ambiguous without client_id (no default) must be explicit error
    try:
        st.encrypt_request("hello")
    except KeyNotSet:
        pass
    else:
        raise AssertionError("multi-key encrypt without client_id must raise")
    # debug off: payloads not recorded
    st.set_debug(False)
    st.encrypt_request('{"secret":"x"}', "client-b")
    assert all("secret" not in e["payload"] for e in st.events[-1:])
    # disabled client rejected
    st.set_client_enabled("client-b", False)
    try:
        st.encrypt_request("hello", "client-b")
    except KeyNotSet:
        pass
    else:
        raise AssertionError("disabled client must be rejected")

if __name__ == "__main__":
    test_envelope_roundtrip_and_tamper(); test_state_flow_and_mock(); test_multi_client_keys_debug_and_login()
    print("ok")
