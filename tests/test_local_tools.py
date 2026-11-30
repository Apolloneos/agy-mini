"""End-to-end test of Agy Mini local_tools.py over its loopback HTTP API."""

import json
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

# Loopback must never travel through a system proxy (Windows registry proxies
# such as Clash/v2ray would abort these connections with WinError 10053).
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

PACKAGE = Path(__file__).resolve().parents[1]
WORK = Path(__file__).resolve().parent / "workspace"
sys.path.insert(0, str(PACKAGE))
import local_tools as lt  # noqa: E402

PORT = 8791
TOKEN = "unittest-token-123"
GOOD_ORIGIN = "chrome-extension://" + "a" * 32
BASE = f"http://127.0.0.1:{PORT}"

passed, failed = [], []


def check(name, condition, detail=""):
    (passed if condition else failed).append(name)
    print(("PASS " if condition else "FAIL ") + name + (f"  [{detail}]" if detail and not condition else ""))


def call(route, payload, token=TOKEN, origin=GOOD_ORIGIN):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["X-Agy-Token"] = token
    if origin is not None:
        headers["Origin"] = origin
    req = urllib.request.Request(
        BASE + route, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers, method="POST",
    )
    for attempt in range(4):  # local stacks occasionally abort fresh loopback sockets
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            body = error.read()
            try:
                body = json.loads(body)
            except ValueError:
                pass
            return error.code, body
        except (ConnectionAbortedError, ConnectionResetError):
            if attempt == 3:
                raise
            time.sleep(0.25)


def main():
    global WORK
    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)  # sync clients may briefly lock .pyc files
    if WORK.exists():
        WORK = WORK.parent / f"workspace-{os.getpid()}"
    shutil.copytree(PACKAGE / "demo-project", WORK)

    workspace = lt.Workspace()
    workspace.root = WORK.resolve()
    server = lt.make_server(TOKEN, workspace, port=PORT)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # 1. Status and browsing
    code, body = call("/status", {})
    check("status returns root", code == 200 and Path(body["root"]).resolve() == WORK.resolve(), body)
    code, body = call("/action", {"action": "list_files", "path": "."})
    check("list_files", code == 200 and "calculator.py" in body["result"]["entries"]
          and "test_calculator.py" in body["result"]["entries"], body)
    code, body = call("/action", {"action": "read_file", "path": "calculator.py"})
    check("read_file", code == 200 and "left - right" in body["result"]["text"], body)
    code, body = call("/action", {"action": "search_text", "path": ".", "query": "def add"})
    check("search_text", code == 200 and any(m["path"] == "calculator.py" for m in body["result"]["matches"]), body)

    # 2. Run the failing check BEFORE fixing (demo bug: add returns left - right)
    code, body = call("/action", {"action": "run_check", "check": "unittest"})
    check("run_check proposal", code == 200 and "approval" in body and "unittest" in body["approval"]["preview"], body)
    ticket = body["approval"]["ticket"]
    code, body = call("/decide", {"ticket": ticket, "accept": True})
    check("unittest fails on seeded bug", code == 200 and body["result"]["exit_code"] != 0
          and "FAILED" in body["result"]["output"], body)

    # 3. Propose the fix, verify preview/diff, confirm, verify write
    code, body = call("/action", {
        "action": "replace_text", "path": "calculator.py",
        "before": "return left - right", "after": "return left + right",
    })
    check("replace proposal with diff", code == 200 and "approval" in body
          and "-" in body["approval"]["preview"] and "left + right" in body["approval"]["preview"], body)
    ticket = body["approval"]["ticket"]
    code, body = call("/decide", {"ticket": ticket, "accept": True})
    check("replace confirmed", code == 200 and body["result"]["status"] == "written", body)
    check("file content fixed", (WORK / "calculator.py").read_text(encoding="utf-8") ==
          "def add(left, right):\n    return left + right\n")

    # 4. Stale ticket cannot be replayed
    code, body = call("/decide", {"ticket": ticket, "accept": True})
    check("stale ticket rejected", code == 400 and "失效" in str(body), body)

    # 5. Re-run the check: tests now pass
    code, body = call("/action", {"action": "run_check", "check": "unittest"})
    code, body = call("/decide", {"ticket": body["approval"]["ticket"], "accept": True})
    check("unittest passes after fix", code == 200 and body["result"]["exit_code"] == 0
          and "OK" in body["result"]["output"], body)

    # 6. create_file with decline path
    code, body = call("/action", {"action": "create_file", "path": "notes.md", "text": "# notes\n"})
    code2, body2 = call("/decide", {"ticket": body["approval"]["ticket"], "accept": False})
    check("create declined", code == 200 and code2 == 200 and body2["result"]["status"] == "declined"
          and not (WORK / "notes.md").exists(), body2)
    code, body = call("/action", {"action": "create_file", "path": "notes.md", "text": "# notes\n"})
    code2, body2 = call("/decide", {"ticket": body["approval"]["ticket"], "accept": True})
    check("create accepted", code == 200 and code2 == 200 and (WORK / "notes.md").is_file(), body2)
    code, body = call("/action", {"action": "create_file", "path": "notes.md", "text": "dup"})
    check("create over existing rejected", code == 400 and "已存在" in str(body), body)

    # 7. replace preview is invalidated if the file changes underneath
    code, body = call("/action", {"action": "replace_text", "path": "notes.md", "before": "# notes", "after": "# N"})
    ticket = body["approval"]["ticket"]
    (WORK / "notes.md").write_text("# changed by someone else\n", encoding="utf-8")
    code, body = call("/decide", {"ticket": ticket, "accept": True})
    check("concurrent edit rejected", code == 400 and "发生变化" in str(body), body)

    # 8. Security boundaries
    code, body = call("/action", {"action": "read_file", "path": "calculator.py"}, token="wrong")
    check("bad token 401", code == 401, body)
    code, body = call("/action", {"action": "list_files"}, origin="https://evil.example")
    check("foreign origin 403", code == 403, body)
    code, body = call("/action", {"action": "read_file", "path": "../AGENTS.md"})
    check("parent traversal blocked", code == 400 and "受保护" in str(body) or code == 400, body)
    code, body = call("/action", {"action": "read_file", "path": "C:\\Windows\\win.ini"})
    check("absolute path blocked", code == 400, body)
    code, body = call("/action", {"action": "list_files"}, token=None)
    check("missing token 401", code == 401, body)

    (WORK / ".env").write_text("SECRET=1\n", encoding="utf-8")
    code, body = call("/action", {"action": "read_file", "path": ".env"})
    check(".env hidden from read", code == 400, body)
    code, body = call("/action", {"action": "list_files", "path": "."})
    check(".env hidden from list", code == 200 and ".env" not in body["result"]["entries"], body)
    code, body = call("/action", {"action": "list_files", "path": "."})

    (WORK / "big.txt").write_bytes(b"x" * 91_000)
    code, body = call("/action", {"action": "read_file", "path": "big.txt"})
    check("90KB size limit", code == 400 and "90 KB" in str(body), body)
    (WORK / "bin.dat").write_bytes(b"a\x00b")
    code, body = call("/action", {"action": "read_file", "path": "bin.dat"})
    check("binary rejected", code == 400, body)
    code, body = call("/action", {"action": "teleport"})
    check("unknown action rejected", code == 400 and "未知" in str(body), body)
    code, body = call("/action", {"action": "run_check", "check": "rm_rf"})
    check("unknown check rejected", code == 400, body)

    # Junction escape: a reparse point inside the workspace must not expose outside files
    try:
        import _winapi
        outside = WORK.parent / "outside-target"
        shutil.rmtree(outside, ignore_errors=True)  # clear locks/locks from previous runs deterministically
        outside.mkdir()
        (outside / "secret.txt").write_text("do not read\n", encoding="utf-8")
        link = WORK / "linkdir"
        try:
            os.rmdir(link)  # a stale junction rmdir's like an empty dir
        except OSError:
            pass
        _winapi.CreateJunction(str(outside), str(link))
        code, body = call("/action", {"action": "read_file", "path": "linkdir/secret.txt"})
        check("junction escape blocked", code == 400, body)
        code, body = call("/action", {"action": "list_files", "path": "."})
        check("junction skipped in listing", code == 200 and not any(
            e.startswith("linkdir") for e in body["result"]["entries"]), body)
    except OSError as error:
        print(f"SKIP junction test (needs privileges): {error}")

    server.shutdown()
    print(f"\n{len(passed)} passed, {len(failed)} failed")
    if failed:
        print("FAILED:", ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
