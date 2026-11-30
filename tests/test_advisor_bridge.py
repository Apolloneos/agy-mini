"""Headless protocol test of the advisor bridge (port 8766 loopback API)."""

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "claude-advisor/gemini-advisor/scripts"
sys.path.insert(0, str(SCRIPTS))
from advisor_bridge import Consultation, make_advisor_server  # noqa: E402

PORT = 8796
BASE = f"http://127.0.0.1:{PORT}"
ORIGIN = "chrome-extension://" + "p" * 32
passed, failed = [], []


def check(name, condition, detail=""):
    (passed if condition else failed).append(name)
    print(("PASS " if condition else "FAIL ") + name + (f"  [{detail}]" if detail and not condition else ""))


def post(route, payload=None, key=None, origin=ORIGIN):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-Agy-Advisor"] = key
    if origin:
        headers["Origin"] = origin
    req = urllib.request.Request(BASE + route, data=json.dumps(payload or {}).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200]


def main():
    job = Consultation("测试问题", None)
    server = make_advisor_server(job, port=PORT)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # GET status page
    with urllib.request.urlopen(BASE + "/advisor/open", timeout=10) as r:
        html = r.read().decode("utf-8")
    check("advisor page served", r.status == 200 and "Agy Mini" in html)
    code, body = post("/advisor/nope", key=job.bootstrap)
    check("unknown route 404", code == 404, body)

    # Claim without/bad key and non-extension origin
    code, body = post("/advisor/claim", key="wrong-key")
    check("bad bootstrap key 401", code == 401, body)
    code, body = post("/advisor/claim", key=job.bootstrap, origin="https://evil.example")
    check("foreign origin 403", code == 403, body)
    code, body = post("/advisor/claim", key=job.bootstrap, origin=None)
    check("missing origin 403", code == 403, body)

    # Valid claim, replay guard
    code, body = post("/advisor/claim", key=job.bootstrap)
    check("claim returns question", code == 200 and body["question"] == "测试问题" and body["finishKey"] == job.finish_key, body)
    code, body = post("/advisor/claim", key=job.bootstrap)
    check("double claim 409", code == 409, body)

    # Finish requires finish key, from same extension origin
    code, body = post("/advisor/finish", {"reply": "建议内容", "error": None}, key=job.bootstrap)
    check("finish with wrong key 401", code == 401, body)
    code, body = post("/advisor/active", key=job.finish_key)
    check("active heartbeat", code == 200 and body["ok"] is True, body)
    code, body = post("/advisor/finish", {"reply": "   ", "error": None}, key=job.finish_key)
    check("empty reply rejected", code == 400, body)
    code, body = post("/advisor/finish", {"reply": None, "error": None}, key=job.finish_key)
    check("malformed finish rejected", code == 400, body)
    code, body = post("/advisor/finish", {"reply": "建议内容", "error": None}, key=job.finish_key)
    check("finish accepted", code == 200 and job.finished.is_set() and job.result == (True, "建议内容"), body)
    code, body = post("/advisor/finish", {"reply": "again", "error": None}, key=job.finish_key)
    check("finish replay 409", code == 409, body)

    # Error channel: claim on the second server, then report an error via finish
    job2 = Consultation("Q2", None)
    server2 = make_advisor_server(job2, port=PORT + 1)
    threading.Thread(target=server2.serve_forever, daemon=True).start()
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT+1}/advisor/claim", data=b"{}",
        headers={"Content-Type": "application/json", "X-Agy-Advisor": job2.bootstrap, "Origin": ORIGIN},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        check("second server claim", r.status == 200 and job2.claimed.is_set())
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT+1}/advisor/finish",
        data=json.dumps({"reply": None, "error": "网页未响应"}).encode(),
        headers={"Content-Type": "application/json", "X-Agy-Advisor": job2.finish_key, "Origin": ORIGIN},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        check("error report path works", r.status == 200)
    check("error result flagged ok=False", job2.result == (False, "网页未响应"), job2.result)
    server.shutdown()
    server2.shutdown()

    print(f"\n{len(passed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
