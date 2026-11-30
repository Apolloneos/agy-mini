"""Natural-language Gemini consultation for Claude Code."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib import error, request
import webbrowser

from advisor_bridge import BridgeError, ask_agy
from delegation import FOOTER, LEVELS, PHASES, ROLE, read_level, request_text, write_level

MAX_PROMPT = 16_000
MAX_REPLY = 24_000
API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_WEB = "https://gemini.google.com/app"


class AdvisorError(Exception):
    pass


IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
MAX_IMAGE = 10_000_000
MAX_TOTAL = 20_000_000
MAX_COUNT = 4
SCREENSHOT_SCRIPT = (
    "Add-Type -AssemblyName System.Drawing; Add-Type -AssemblyName System.Windows.Forms; "
    "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen; "
    "$bmp=New-Object System.Drawing.Bitmap($b.Width,$b.Height); "
    "$g=[System.Drawing.Graphics]::FromImage($bmp); "
    "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
    "$p=Join-Path $env:TEMP ('agy-shot-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'.png'); "
    "$bmp.Save($p,[System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose(); $p"
)


def capture_screen():
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", SCREENSHOT_SCRIPT],
            capture_output=True, text=True, timeout=30, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (subprocess.SubprocessError, OSError) as failure:
        raise AdvisorError("截屏失败（需要 Windows PowerShell 与桌面会话）。") from failure
    last = result.stdout.strip().splitlines()
    if not last or not last[-1].strip():
        raise AdvisorError("截屏没有产出文件。请在有桌面的会话中使用 --screenshot。")
    return Path(last[-1].strip())


def collect_images(paths, screenshot, encode):
    images, total = [], 0
    if screenshot:
        paths = [capture_screen()] + list(paths)
    for path in paths:
        mime = IMAGE_MIME.get(path.suffix.lower())
        if mime is None:
            raise AdvisorError(f"附件只支持 png/jpg/jpeg/webp 图片：{path}")
        try:
            data = path.read_bytes()
        except OSError:
            raise AdvisorError(f"附件图片不存在或不可读：{path}") from None
        if not data or len(data) > MAX_IMAGE:
            raise AdvisorError(f"附件图片为空或超过 10MB：{path}")
        if len(images) >= MAX_COUNT or total + len(data) > MAX_TOTAL:
            raise AdvisorError("图片附件最多 4 张，且合计不超过 20MB。")
        total += len(data)
        image = {"name": path.name, "mime": mime}
        if encode:
            image["b64"] = base64.b64encode(data).decode()
        images.append(image)
    return images


def ask_api(question, level, phase):
    key = os.environ.get("AGY_GEMINI_API_KEY", "").strip()
    model = os.environ.get("AGY_GEMINI_MODEL", "").strip()
    if not key or not re.fullmatch(r"gemini-[a-z0-9][a-z0-9.-]{0,90}", model):
        raise AdvisorError("API 模式需要 AGY_GEMINI_API_KEY 和有效的 AGY_GEMINI_MODEL。")

    name, delegation = LEVELS[level]
    system = (f"{ROLE}\n\n【模式：{name}】{delegation}\n{PHASES[phase]}\n{FOOTER}")
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": question}]}],
        "generationConfig": {"maxOutputTokens": 4096},
    }
    http_request = request.Request(
        f"{API_ROOT}/{model}:generateContent",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    # Avoid redirects that could forward the API key to a different host.
    class NoRedirect(request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    try:
        with request.build_opener(NoRedirect()).open(http_request, timeout=85) as response:
            wire = response.read(512_001)
        if len(wire) > 512_000:
            raise AdvisorError("Gemini API 返回的响应超出大小上限。")
        result = json.loads(wire)
    except error.HTTPError as failure:
        raise AdvisorError(
            f"Gemini API 返回 HTTP {failure.code}。请检查模型、密钥、额度和计费配置。"
        ) from None
    except (OSError, ValueError):
        raise AdvisorError("Gemini API 请求失败或响应无法读取。") from None

    if not isinstance(result, dict):
        raise AdvisorError("Gemini API 返回了无法识别的响应。")
    candidates = result.get("candidates")
    if not candidates or not isinstance(candidates, list) or not isinstance(candidates[0], dict):
        raise AdvisorError("Gemini API 未返回建议。")
    candidate = candidates[0]
    if candidate.get("finishReason") not in {None, "STOP"}:
        raise AdvisorError("Gemini 的建议没有正常生成完毕。请缩小问题后重试。")
    content = candidate.get("content")
    parts = content.get("parts", []) if isinstance(content, dict) else []
    reply = "\n".join(
        part["text"] for part in parts
        if isinstance(part, dict) and not part.get("thought") and isinstance(part.get("text"), str)
    ).strip()
    if not reply:
        raise AdvisorError("Gemini API 未返回可用的文字建议。")
    return reply


def ask_browser(question, wait_seconds):
    import tkinter as tk
    from tkinter import ttk

    try:
        root = tk.Tk()
    except tk.TclError:
        raise AdvisorError("无法打开顾问窗口。网页模式需要可交互的桌面和 Tk。") from None
    root.title("Agy Mini · Gemini 顾问")
    root.geometry("760x635")
    root.minsize(510, 450)
    root.attributes("-topmost", True)
    root.after(1000, lambda: root.attributes("-topmost", False))
    result = None
    expired = False

    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(2, weight=1)
    frame.rowconfigure(5, weight=1)
    ttk.Label(frame, text="请先查看拟发内容，再手动交给 Gemini。").grid(row=0, sticky="w")
    ttk.Label(frame, text="发给 Gemini 的问题").grid(row=1, sticky="w", pady=(12, 4))
    prompt = tk.Text(frame, height=9, wrap="word", undo=True)
    prompt.grid(row=2, column=0, sticky="nsew")
    prompt.insert("1.0", question)

    status = tk.StringVar(value=f"等待最多 {wait_seconds // 60} 分钟。")
    controls = ttk.Frame(frame)
    controls.grid(row=3, sticky="w", pady=8)

    def copy_question():
        value = prompt.get("1.0", "end-1c").strip()
        if not value:
            status.set("问题为空，请补充后再复制。")
            return
        root.clipboard_clear()
        root.clipboard_append(value)
        status.set("已复制文字。在 Gemini 网页粘贴并发送。")

    def open_gemini():
        if not webbrowser.open(GEMINI_WEB):
            status.set("无法打开浏览器。请在已有标签页中打开 Gemini。")

    ttk.Button(controls, text="复制问题", command=copy_question).pack(side="left")
    ttk.Button(controls, text="打开 Gemini", command=open_gemini).pack(side="left", padx=8)
    ttk.Label(frame, text="从 Gemini 复制回来的建议（支持 Markdown 原文）").grid(row=4, sticky="w", pady=(5, 4))
    answer = tk.Text(frame, height=9, wrap="word", undo=True)
    answer.grid(row=5, column=0, sticky="nsew")

    def submit():
        nonlocal result
        value = answer.get("1.0", "end-1c").strip()
        if not value:
            status.set("请先把 Gemini 的回复粘贴到下面的输入框。")
            return
        if len(value) > MAX_REPLY:
            status.set(f"回复超过 {MAX_REPLY} 字，请删去无关段落后再提交。")
            return
        result = value
        root.destroy()

    def expire():
        nonlocal expired
        expired = True
        root.destroy()

    footer = ttk.Frame(frame)
    footer.grid(row=6, sticky="ew", pady=(10, 0))
    ttk.Button(footer, text="交回 Claude Code", command=submit).pack(side="right")
    ttk.Button(footer, text="取消", command=root.destroy).pack(side="right", padx=8)
    ttk.Label(frame, textvariable=status, wraplength=450).grid(row=7, sticky="w", pady=(8, 0))
    root.after(wait_seconds * 1000, expire)
    prompt.focus_set()
    root.mainloop()
    if result is None:
        raise AdvisorError("顾问等待超时。" if expired else "已取消本次顾问会诊。")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["agy", "web", "api"], default="agy")
    parser.add_argument("--prompt-file", type=Path, help="UTF-8 prompt file; otherwise read stdin")
    parser.add_argument("--wait-seconds", type=int, default=240)
    parser.add_argument("--level", type=int, choices=LEVELS)
    parser.add_argument("--phase", choices=PHASES, default="route")
    parser.add_argument("--chat", help="agy 模式续接上一轮返回的对话路径；省略则新开对话")
    parser.add_argument("--image", action="append", default=[], type=Path,
                        help="附本地图片给顾问（png/jpg/jpeg/webp，可重复，≤4 张/≤20MB）")
    parser.add_argument("--screenshot", action="store_true", help="截取全屏作为附图（CLI 报错现场等）")
    settings = parser.add_mutually_exclusive_group()
    settings.add_argument("--show-level", action="store_true")
    settings.add_argument("--set-level", type=int, choices=LEVELS)
    args = parser.parse_args(argv)
    if not 60 <= args.wait_seconds <= 480:
        parser.error("--wait-seconds must be between 60 and 480.")
    if args.chat and args.mode != "agy":
        parser.error("--chat 仅支持 agy 模式。")
    if (args.image or args.screenshot) and args.mode == "api":
        parser.error("api 模式暂不支持图片附件，请改用 agy 模式。")
    try:
        if args.set_level is not None:
            write_level(args.set_level)
            name = LEVELS[args.set_level][0]
            note = "（当前进程若设置了 AGY_ADVISOR_LEVEL，会优先使用该环境变量。）"
            sys.stdout.buffer.write(f"已保存默认顾问强度 {args.set_level} · {name}{note}\n".encode("utf-8"))
            return 0
        level = read_level(args.level)
        if args.show_level:
            sys.stdout.buffer.write(f"{level} · {LEVELS[level][0]}\n".encode("utf-8"))
            return 0
        raw = (args.prompt_file.open("rb") if args.prompt_file else sys.stdin.buffer)
        try:
            data = raw.read(MAX_PROMPT * 4 + 3)
        finally:
            if args.prompt_file:
                raw.close()
        question = data.decode("utf-8-sig").strip()
        if not question or len(question) > MAX_PROMPT or len(data) == MAX_PROMPT * 4 + 3:
            raise AdvisorError(f"请提供非空的自然语言问题，最多 {MAX_PROMPT} 字。")
        chat = ""
        if args.mode == "api":
            reply = ask_api(question, level, args.phase)
        else:
            images = collect_images(args.image, args.screenshot, encode=args.mode == "agy")
            if images:
                names = "、".join(f"{img['name']}（{img['mime']}）" for img in images)
                note = f"\n\n【附件】本条消息随图 {len(images)} 张：{names}。图片已与问题一并出现在输入框中，请直接观察分析；引用时可用文件名指代。"
                if args.mode == "web":
                    note = f"\n\n【附件】需手动把 {names} 粘贴进 Gemini 后再发送。"
                question += note
            question = request_text(question, level, args.phase, resumed=bool(args.chat))
            if args.mode == "web":
                reply = ask_browser(question, args.wait_seconds)
            else:
                reply, chat = ask_agy(question, args.wait_seconds, args.chat, images)
        if len(reply) > MAX_REPLY:
            raise AdvisorError("顾问回复过长。请缩小问题后重试。")
    except (AdvisorError, BridgeError, OSError, ValueError, ImportError) as exc:
        sys.stderr.buffer.write((f"Agy Advisor: {exc}\n").encode("utf-8", errors="replace"))
        return 1
    out = reply + ("\n\n[[AGY_CHAT]] " + chat if chat else "") + "\n"
    sys.stdout.buffer.write(out.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

