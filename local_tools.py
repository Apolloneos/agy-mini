"""Local project tools for Agy Mini. Python 3.10+; no third-party dependencies."""

import difflib
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765
LIMIT = 90_000
SKIP = {".git", ".env", ".ssh", ".venv", "node_modules", "__pycache__"}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}


def hidden(name):
    name = name.lower()
    return name in SKIP or name.startswith(".env.") or Path(name).suffix in SECRET_SUFFIXES


def is_link(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)


def pick_folder():
    script = """
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.Show()
$picker = New-Object System.Windows.Forms.FolderBrowserDialog
$picker.Description = 'Agy Mini - Select project folder'
$picker.ShowNewFolderButton = $false
try {
    if ($picker.ShowDialog($owner) -eq 'OK') {
        [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($picker.SelectedPath))
    }
} finally {
    $picker.Dispose()
    $owner.Dispose()
}
"""
    import base64

    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", script],
        capture_output=True, text=True, timeout=180, check=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    selection = result.stdout.strip()
    return Path(base64.b64decode(selection).decode("utf-8")).resolve(strict=True) if selection else None


class Workspace:
    def __init__(self):
        self.root = None
        self.pending = None

    def path(self, value, allow_root=False, new_file=False):
        if self.root is None:
            raise ValueError("请先选择项目文件夹。")
        if not isinstance(value, str) or not value or len(value) > 500:
            raise ValueError("需要有效的项目相对路径。")
        raw = Path(value)
        if raw.anchor or ":" in value or ".." in raw.parts or any(hidden(p) for p in raw.parts):
            raise ValueError("路径超出工作区或指向受保护的文件。")
        target = self.root
        for index, part in enumerate(raw.parts):
            reserved = os.path.isreserved(part) if hasattr(os.path, "isreserved") else Path(part).is_reserved()
            if part.endswith((" ", ".")) or reserved:
                raise ValueError("不支持该 Windows 文件名。")
            target = target / part
            try:
                if is_link(target):
                    raise ValueError("不跟随符号链接、目录联接或其他重解析点。")
            except FileNotFoundError:
                if not (new_file and index == len(raw.parts) - 1 and target.parent.is_dir()):
                    raise
        target = target.resolve(strict=not new_file)
        if not target.is_relative_to(self.root) or (target == self.root and not allow_root):
            raise ValueError("路径超出文件操作范围。")
        return target

    def read(self, value):
        target = self.path(value)
        if not target.is_file():
            raise ValueError("目标需要是普通文本文件。")
        with target.open("rb") as file:
            content = file.read(LIMIT + 1)
        if len(content) > LIMIT:
            raise ValueError("文件超过 90 KB，请选择较小的文件。")
        if b"\0" in content:
            raise ValueError("仅支持 UTF-8 文本文件。")
        return target, content.decode("utf-8")

    def propose(self, action):
        self.pending = None
        kind = action.get("action")
        if kind == "list_files":
            folder = self.path(action.get("path", "."), allow_root=True)
            if not folder.is_dir():
                raise ValueError("目标需要是目录。")
            entries = []
            for entry in sorted(folder.iterdir(), key=lambda path: path.name.lower()):
                if hidden(entry.name):
                    continue
                if is_link(entry):
                    continue
                entries.append(entry.relative_to(self.root).as_posix() + ("/" if entry.is_dir() else ""))
                if len(entries) == 200:
                    break
            return {"result": {"entries": entries, "limit": 200}}
        if kind == "read_file":
            _, content = self.read(action.get("path"))
            return {"result": {"path": action["path"], "text": content}}
        if kind == "search_text":
            return {"result": self.search(action.get("path", "."), action.get("query"))}
        if kind == "create_file":
            name, content = action.get("path"), action.get("text")
            target = self.path(name, new_file=True)
            if target.exists():
                raise ValueError("目标文件已存在，请先读取，再使用替换工具。")
            if not isinstance(content, str) or "\0" in content or len(content.encode("utf-8")) > LIMIT:
                raise ValueError("新文件需要是 90 KB 以内的 UTF-8 文本。")
            return self.confirmation(kind, f"新建 {name}\n\n{content}", (name, content, target))
        if kind == "replace_text":
            target, original = self.read(action.get("path"))
            before, after = action.get("before"), action.get("after")
            if not isinstance(before, str) or not before or not isinstance(after, str) or before == after:
                raise ValueError("替换需要非空的 before 和不同的 after。")
            if "\r\n" in original and "\n" not in original.replace("\r\n", ""):
                before, after = [s.replace("\r\n", "\n").replace("\n", "\r\n") for s in (before, after)]
            if original.count(before) != 1:
                raise ValueError("before 必须在文件中准确且只出现一次。")
            updated = original.replace(before, after, 1)
            if len(updated.encode("utf-8")) > LIMIT:
                raise ValueError("修改后文件超过 90 KB。")
            diff_lines = difflib.unified_diff(
                original.splitlines(keepends=True), updated.splitlines(keepends=True),
                fromfile=action["path"], tofile=action["path"] + " (修改后)", lineterm="",
            )
            diff = "\n".join(line.rstrip("\r\n") for line in diff_lines)
            return self.confirmation(kind, diff, (action["path"], original, updated, target))
        if kind == "run_check":
            check = action.get("check")
            commands = {
                "unittest": [sys.executable, "-m", "unittest", "discover"],
                "pytest": [sys.executable, "-m", "pytest", "-q"],
                "git_diff_check": ["git", "diff", "--check"],
                "npm_test": ["npm.cmd", "test"],
            }
            if not isinstance(check, str) or check not in commands:
                raise ValueError("未知的检查名称。")
            command = commands[check]
            executable = shutil.which(command[0])
            if not executable:
                raise ValueError("未找到检查程序：" + command[0])
            command[0] = executable
            display = subprocess.list2cmdline(command)
            return self.confirmation(kind, f"{display}\n\n工作目录：{self.root}", (check, command))
        raise ValueError("未知的工具动作。")

    def search(self, folder, query):
        if not isinstance(query, str) or not query.strip() or len(query) > 200 or "\n" in query or "\r" in query:
            raise ValueError("搜索词需要是 200 字以内的单行文本。")
        directory = self.path(folder, allow_root=True)
        if not directory.is_dir():
            raise ValueError("搜索范围需要是目录。")

        matches = []
        scanned = 0
        needle = query.casefold()
        for parent, dirs, files in os.walk(directory):
            base = Path(parent)
            dirs[:] = sorted(name for name in dirs if not hidden(name) and not is_link(base / name))
            for name in sorted(files):
                if hidden(name):
                    continue
                if scanned == 300 or len(matches) >= 40:
                    return {"matches": matches, "scanned": scanned, "limited": True}
                scanned += 1
                path = (base / name).relative_to(self.root).as_posix()
                try:
                    _, content = self.read(path)
                except (OSError, ValueError):
                    continue
                for number, line in enumerate(content.splitlines(), 1):
                    if needle in line.casefold():
                        snippet = line.strip()
                        offset = max(0, snippet.casefold().find(needle) - 50)
                        matches.append({"path": path, "line": number, "text": snippet[offset:offset + 320]})
                        if len(matches) >= 40:
                            return {"matches": matches, "scanned": scanned, "limited": True}
        return {"matches": matches, "scanned": scanned, "limited": False}

    def confirmation(self, kind, preview, data):
        ticket = secrets.token_urlsafe(18)
        self.pending = (ticket, kind, data)
        return {"approval": {"ticket": ticket, "kind": kind, "preview": preview}}

    def decide(self, ticket, accepted):
        if self.pending is None or ticket != self.pending[0]:
            raise ValueError("确认已失效，请重新读取本轮回复。")
        _, kind, data = self.pending
        self.pending = None
        if accepted is not True:
            return {"result": {"status": "declined"}}
        if kind == "create_file":
            path, text, target = data
            if self.path(path, new_file=True) != target:
                raise ValueError("目标位置在预览后发生变化，请重新确认。")
            with target.open("xb") as file:
                file.write(text.encode("utf-8"))
            return {"result": {"status": "created", "path": path}}
        if kind == "replace_text":
            path, original, updated, target = data
            current_target, current = self.read(path)
            if current_target != target or original != current:
                raise ValueError("文件在预览后发生变化，请重新读取。")
            mode = stat.S_IMODE(target.stat().st_mode)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as file:
                temp = Path(file.name)
                try:
                    file.write(updated.encode("utf-8"))
                    file.close()
                    temp.chmod(mode)
                    os.replace(temp, target)
                finally:
                    temp.unlink(missing_ok=True)
            return {"result": {"status": "written", "path": path}}
        check, command = data
        return {"result": self.run_check(check, command)}

    def run_check(self, check, command):
        # Use a file so large build logs cannot fill the service's memory.
        # Do not pass the bridge token or request data to the subprocess.
        result = {"check": check}
        with tempfile.TemporaryFile() as output:
            with subprocess.Popen(command, cwd=self.root, stdin=subprocess.DEVNULL,
                                  stdout=output, stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) as process:
                try:
                    result["exit_code"] = process.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    if os.name == "nt":
                        subprocess.run(
                            [str(Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"),
                             "/PID", str(process.pid), "/T", "/F"],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=False,
                        )
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                    result["status"] = "timeout"
            size = output.seek(0, os.SEEK_END)
            output.seek(max(0, size - 8_000))
            result["output"] = output.read(8_000).decode("utf-8", errors="replace")
            result["truncated"] = size > 8_000
        return result


def make_server(token, workspace, port=PORT):
    gate = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            origin = self.headers.get("Origin")
            if origin and origin.startswith("chrome-extension://"):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            origin = self.headers.get("Origin", "")
            if not origin.startswith("chrome-extension://"):
                return self.reply(403, {"error": "仅允许 Chrome 扩展访问。"})
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Agy-Token")
            self.end_headers()

        def do_POST(self):
            origin = self.headers.get("Origin", "")
            if origin and not origin.startswith("chrome-extension://"):
                return self.reply(403, {"error": "仅允许 Chrome 扩展访问。"})
            if not hmac.compare_digest(self.headers.get("X-Agy-Token", "").encode(), token.encode()):
                return self.reply(401, {"error": "配对码不匹配，请使用当前启动窗口中的配对码。"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 700_000:
                    raise ValueError("请求大小不受支持。")
                data = json.loads(self.rfile.read(length).decode())
                if not isinstance(data, dict):
                    raise ValueError("需要 JSON 对象。")
                if self.path == "/status":
                    root = workspace.root
                    return self.reply(200, {"root": str(root) if root else ""})
                with gate:
                    if self.path == "/pick":
                        selected = pick_folder()
                        if selected:
                            workspace.root = selected
                            workspace.pending = None
                        answer = {"root": str(workspace.root) if workspace.root else ""}
                    elif self.path == "/action":
                        answer = workspace.propose(data)
                    elif self.path == "/decide":
                        answer = workspace.decide(data.get("ticket"), data.get("accept"))
                    else:
                        return self.reply(404, {"error": "未知接口。"})
                return self.reply(200, answer)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                return self.reply(400, {"error": str(error)})

        def log_message(self, *_args):
            return

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    token = secrets.token_urlsafe(24)
    try:
        server = make_server(token, Workspace())
    except OSError as error:
        raise SystemExit(f"Agy Mini could not listen on 127.0.0.1:{PORT}: {error}") from error
    print("\n  Agy Mini  |  Local tools", flush=True)
    print(f"\n  Pairing code: {token}\n\n  Keep this window open. Press Ctrl+C to stop.\n", flush=True)
    try:
        with server:
            server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

