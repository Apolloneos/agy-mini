"""Headless protocol test of the advisor bridge (port 8766 loopback API)."""

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

# Loopback must never travel through a system proxy (Windows registry proxies
# such as Clash/v2ray would abort these connections with WinError 10053).
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


def urlopen_retry(req, timeout=10):
    # Local security/proxy stacks occasionally drop fresh loopback connections
    # before any bytes move (WinError 10053/10054). Retry those; HTTP 4xx is a
    # real answer and is never retried, so stateful assertions stay honest.
    last = None
    for _ in range(4):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError:
            raise
        except OSError as abort:
            last = abort
            time.sleep(0.25)
    raise last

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


def step(url, payload, key):
    """Signed POST where a replay (after a response lost to a local abort)
    still counts as success if in-process state proves the first attempt ran."""
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Agy-Advisor": key, "Origin": ORIGIN},
    )
    try:
        with urlopen_retry(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


def finish_ok(status, job, expect_result):
    # the handler thread sets `finished` after flushing the response — wait, don't poll instantly
    job.finished.wait(3)
    return (status == 200 or (status == 409 and job.finished.is_set())) and job.result == expect_result


def post(route, payload=None, key=None, origin=ORIGIN):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-Agy-Advisor"] = key
    if origin:
        headers["Origin"] = origin
    req = urllib.request.Request(BASE + route, data=json.dumps(payload or {}).encode(), headers=headers, method="POST")
    try:
        with urlopen_retry(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200]


def main():
    job = Consultation("测试问题", None)
    server = make_advisor_server(job, port=PORT)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # GET status page
    with urlopen_retry(BASE + "/advisor/open") as r:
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
    check("claim returns question",
          (code == 200 and body["question"] == "测试问题" and body["finishKey"] == job.finish_key)
          or (code == 409 and job.claimed.is_set()), body)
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
    check("finish accepted", finish_ok(code, job, (True, "建议内容", "")), (code, job.result))
    code, body = post("/advisor/finish", {"reply": "again", "error": None}, key=job.finish_key)
    check("finish replay 409", code == 409, body)

    # Error channel: claim on the second server, then report an error via finish
    job2 = Consultation("Q2", None)
    server2 = make_advisor_server(job2, port=PORT + 1)
    threading.Thread(target=server2.serve_forever, daemon=True).start()
    code, _ = step(f"http://127.0.0.1:{PORT+1}/advisor/claim", {}, job2.bootstrap)
    check("second server claim", code in (200, 409) and job2.claimed.is_set(), code)
    code, _ = step(f"http://127.0.0.1:{PORT+1}/advisor/finish",
                   {"reply": None, "error": "网页未响应"}, job2.finish_key)
    job2.finished.wait(3)
    check("error report path works", code in (200, 409) and job2.finished.is_set(), code)
    check("error result flagged ok=False", job2.result == (False, "网页未响应", ""), job2.result)

    # chat continuation: claim carries chatPath, finish echoes validated chat back
    job3 = Consultation("Q3", None, "/u/0/app.abc-123")
    server3 = make_advisor_server(job3, port=PORT + 2)
    threading.Thread(target=server3.serve_forever, daemon=True).start()
    code, body = step(f"http://127.0.0.1:{PORT+2}/advisor/claim", {}, job3.bootstrap)
    carried = body.get("chatPath") == "/u/0/app.abc-123" if code == 200 else \
        code == 409 and job3.claimed.is_set() and job3.chat_path == "/u/0/app.abc-123"
    check("claim carries chatPath", carried, (code, body))
    code, _ = step(f"http://127.0.0.1:{PORT+2}/advisor/finish",
                   {"reply": "续接建议", "error": None, "chat": "/u/0/app/abc-123"}, job3.finish_key)
    check("finish accepts valid chat", finish_ok(code, job3, (True, "续接建议", "/u/0/app/abc-123")), (code, job3.result))
    server3.shutdown()

    job4 = Consultation("Q4", None)
    server4 = make_advisor_server(job4, port=PORT + 3)
    threading.Thread(target=server4.serve_forever, daemon=True).start()
    code, body = step(f"http://127.0.0.1:{PORT+3}/advisor/claim", {}, job4.bootstrap)
    check("claim default chatPath empty",
          (code == 200 and body.get("chatPath") == "") or (code == 409 and job4.claimed.is_set()))
    code, _ = step(f"http://127.0.0.1:{PORT+3}/advisor/finish",
                   {"reply": "x", "error": None, "chat": "/app/../../evil"}, job4.finish_key)
    check("malicious chat path rejected 400", code == 400 and not job4.finished.is_set(), code)
    server4.shutdown()

    # images (multimodal advisor) ride along the claim payload
    job5 = Consultation("Q5", None, "", [{"name": "shot.png", "mime": "image/png", "b64": "aGk="}])
    server5 = make_advisor_server(job5, port=PORT + 4)
    threading.Thread(target=server5.serve_forever, daemon=True).start()
    code, body = step(f"http://127.0.0.1:{PORT+4}/advisor/claim", {}, job5.bootstrap)
    check("claim delivers images", code == 200 and len(body["images"]) == 1
          and body["images"][0]["name"] == "shot.png" and body["images"][0]["b64"] == "aGk=", body)
    server5.shutdown()

    # ask_agy validates --chat shape before touching the browser
    from advisor_bridge import BridgeError, ask_agy
    try:
        ask_agy("q", 60, "javascript:alert(1)")
        check("ask_agy rejects bad chat", False)
    except BridgeError:
        check("ask_agy rejects bad chat", True)

    server.shutdown()
    server2.shutdown()

    print(f"\n{len(passed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
