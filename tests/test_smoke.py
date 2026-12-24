import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.processing import prepare_request, process_response

def test_prepare_adds_header_and_signature():
    out = prepare_request({"method":"POST","url":"https://api.example.com/x","headers":{"A":"1"},"body":"{}"})
    assert out["headers"]["X-Demo-Processed"] == "1"
    assert len(out["headers"]["X-Demo-Signature"]) == 64
    assert out["headers"]["A"] == "1"

def test_process_response_annotates_json():
    out = process_response({"status":200,"headers":{},"body":json.dumps({"ok":True})})
    assert json.loads(out["body"])["demo_processed"] is True
    assert out["headers"]["X-Demo-Response-Processed"] == "1"

def test_no_transport_terms_in_public_surface():
    root = pathlib.Path(__file__).resolve().parents[1]
    for p in list((root/"app").glob("*.py")) + [root/"README.md"]:
        text = p.read_text().lower()
        for term in ("mqtt", "broker", "topic"):
            assert term not in text, f"{term} leaked in {p}"

if __name__ == "__main__":
    test_prepare_adds_header_and_signature(); test_process_response_annotates_json()
    test_no_transport_terms_in_public_surface(); print("ok")
