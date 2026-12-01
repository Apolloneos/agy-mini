"""One-shot loopback broker for Agy Mini's Gemini advisor extension."""

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time

PORT = 8766
MAX_REPLY = 24_000
CHAT_RE = re.compile(r"^/(?:u/\d+/)?(?:app|chat)/[\w.\-]{1,120}/?$")
BROWSER_PATHS = {
    "edge": Path("Microsoft/Edge/Application/msedge.exe"),
    "chrome": Path("Google/Chrome/Application/chrome.exe"),
}


class BridgeError(Exception):
    pass


def valid_chat_path(value):
    return isinstance(value, str) and bool(CHAT_RE.fullmatch(value))


class Consultation:
    def __init__(self, text, account=None, chat_path=None, images=None):
        self.text = text
        self.account = account
        self.chat_path = chat_path or ""
        self.images = images or []
        self.bootstrap = secrets.token_urlsafe(32)
        self.finish_key = secrets.token_urlsafe(32)
        self.claimed = threading.Event()
        self.finished = threading.Event()
        self.lock = threading.Lock()
        self.result = None


def make_advisor_server(job, port=PORT):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def write(self, status, body, content_type):
            origin = self.headers.get("Origin", "")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
            if re.fullmatch(r"chrome-extension://[a-p]{32}", origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.end_headers()
            self.wfile.write(body)

        def respond(self, status, value):
            self.write(status, json.dumps(value, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def do_GET(self):
            if self.path != "/advisor/open":
                return self.respond(404, {"error": "Unknown route."})
            page = ("<!doctype html><meta charset=utf-8><title>Agy Mini 顾问</title>"
                    "<h1>正在打开 Agy Mini 顾问</h1>"
                    "<p>页面若一直停在这里，请检查当前浏览器配置是否已安装并重新加载 Agy Mini。</p>")
            self.write(200, page.encode("utf-8"), "text/html; charset=utf-8")

        def do_OPTIONS(self):
            origin = self.headers.get("Origin", "")
            if not re.fullmatch(r"chrome-extension://[a-p]{32}", origin):
                return self.respond(403, {"error": "Chrome or Edge extension required."})
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Agy-Advisor")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def do_POST(self):
            origin = self.headers.get("Origin", "")
            if not re.fullmatch(r"chrome-extension://[a-p]{32}", origin):
                return self.respond(403, {"error": "Chrome or Edge extension required."})
            if self.path not in {"/advisor/claim", "/advisor/active", "/advisor/finish"}:
                return self.respond(404, {"error": "Unknown route."})
            claim = self.path == "/advisor/claim"
            key = self.headers.get("X-Agy-Advisor", "").encode("utf-8")
            expected = job.bootstrap if claim else job.finish_key
            if not hmac.compare_digest(key, expected.encode("ascii")):
                return self.respond(401, {"error": "顾问任务的本次配对已失效。"})
            with job.lock:
                if claim:
                    if job.claimed.is_set():
                        return self.respond(409, {"error": "本次顾问任务已由其他标签页接收。"})
                    # Bind the result to the extension that redeemed the one-time capability.
                    job.extension = origin
                    job.claimed.set()
                    return self.respond(200, {"question": job.text, "finishKey": job.finish_key,
                                              "account": job.account, "chatPath": job.chat_path,
                                              "images": job.images})
                if not job.claimed.is_set() or origin != job.extension or job.finished.is_set():
                    return self.respond(409, {"error": "本次顾问任务无法再提交。"})
                if self.path == "/advisor/active":
                    return self.respond(200, {"ok": True})
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 300_000:
                        raise ValueError
                    data = json.loads(self.rfile.read(size))
                    if not isinstance(data, dict):
                        raise ValueError
                    reply, error, chat = data.get("reply"), data.get("error"), data.get("chat")
                    if chat and not valid_chat_path(chat):
                        raise ValueError
                    if isinstance(reply, str) and 0 < len(reply.strip()) <= MAX_REPLY and error is None:
                        result = (True, reply.strip(), chat or "")
                    elif isinstance(error, str) and 0 < len(error.strip()) <= 1_000 and reply is None:
                        result = (False, error.strip(), "")
                    else:
                        raise ValueError
                except (ValueError, UnicodeError):
                    return self.respond(400, {"error": "顾问回复内容或长度无效。"})
                job.result = result
                job.finished.set()  # commit before ack: a lost response must not strand the waiter
                return self.respond(200, {"ok": True})

    class AdvisorServer(ThreadingHTTPServer):
        # Windows address reuse can let two local processes bind the same port.
        allow_reuse_address = os.name != "nt"

    return AdvisorServer(("127.0.0.1", port), Handler)


def open_browser(url):
    browser = os.environ.get("AGY_ADVISOR_BROWSER", "edge").strip().lower()
    if browser not in BROWSER_PATHS:
        raise BridgeError("AGY_ADVISOR_BROWSER 只支持 edge 或 chrome。")
    for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        directory = os.environ.get(name)
        if directory:
            executable = Path(directory) / BROWSER_PATHS[browser]
            if executable.is_file():
                subprocess.Popen(
                    [str(executable), url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                return
    raise BridgeError(f"未找到 {browser}。请安装浏览器或用 AGY_ADVISOR_BROWSER 指定已装扩展的浏览器。")


def ask_agy(question, wait_seconds, chat_path=None, images=None):
    account = os.environ.get("AGY_ADVISOR_ACCOUNT", "").strip()
    if account and not re.fullmatch(r"[0-9]{1,3}", account):
        raise BridgeError("AGY_ADVISOR_ACCOUNT 需要填写 Gemini 地址里 /u/ 后的数字。")
    if chat_path and not valid_chat_path(chat_path):
        raise BridgeError("--chat 需要上一轮回复末尾 [[AGY_CHAT]] 返回的对话路径，形如 /app/<id> 或 /u/0/app/<id>。")
    job = Consultation(question, account or None, chat_path, images or [])
    started = time.monotonic()
    try:
        server = make_advisor_server(job)
    except OSError:
        raise BridgeError(f"顾问端口 {PORT} 已占用。请等另一条顾问请求结束后再试。") from None
    with server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            open_browser(f"http://127.0.0.1:{PORT}/advisor/open#{job.bootstrap}")
            if not job.claimed.wait(min(wait_seconds, 35)):
                raise BridgeError("浏览器未接收顾问请求。请检查已登录浏览器的 Agy Mini 是否更新并重新加载。")
            if not job.finished.wait(max(0, wait_seconds - (time.monotonic() - started))):
                raise BridgeError("等待 Gemini 网页回复超时。请查看顾问标签页和 Gemini 网页状态。")
        finally:
            server.shutdown()
            thread.join()
    ok, text, chat = job.result
    if not ok:
        raise BridgeError(text)
    return text, chat

