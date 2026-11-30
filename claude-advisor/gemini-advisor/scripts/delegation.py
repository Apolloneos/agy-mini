"""Advisor delegation policy shared by the CLI entry points."""

import json
import os
from pathlib import Path
import tempfile

DEFAULT_LEVEL = 2
LEVELS = {
    1: ("按需请教", "聚焦本次明确需要你判断的一个难点。请给出意见、关键假设和验证办法，并说明哪些部分交给当地执行者自行判断。其余任务由执行者安排。"),
    2: ("共同规划", "请先决定本任务的分工，再提供主方案、关键步骤及验收条件。明确哪些细节由当地执行者结合仓库自行决定，哪些分歧需要回到你这里。"),
    3: ("顾问主导", "请先明确分工。由你决定方案、实施顺序、应改的文件或应运行的检查、各步的通过条件，再由当地执行者按实际环境落实。证据不足时，先列出要读取的文件或应取得的证据，等待执行者回报。请给出与实际证据相符的路径和操作。"),
}
PHASES = {
    "route": "当前阶段是制定分工和方案。请明确你的职责、执行者的职责，以及下一步。",
    "decision": "当前阶段是根据新证据做决定。请更新必要的分工，给出下一步和触发重新会诊的条件。",
    "review": "当前阶段是复核实测。请判断哪些验收条件已满足、哪些还需补证据，并给出下一步。",
}


def settings_file():
    explicit = os.environ.get("AGY_ADVISOR_DATA_DIR")
    if explicit:
        return Path(explicit).expanduser() / "advisor-settings.json"
    local_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_data) if local_data else Path.home() / ".config"
    return base / "AgyMini" / "advisor-settings.json"


def parse_level(value):
    try:
        level = int(value)
    except (ValueError, TypeError):
        raise ValueError("顾问强度需要是 1、2 或 3。") from None
    if level not in LEVELS:
        raise ValueError("顾问强度需要是 1、2 或 3。")
    return level


def read_level(override=None):
    if override is not None:
        return parse_level(override)
    environment = os.environ.get("AGY_ADVISOR_LEVEL", "").strip()
    if environment:
        return parse_level(environment)
    try:
        configuration = json.loads(settings_file().read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return DEFAULT_LEVEL
    except (OSError, ValueError):
        raise ValueError("无法读取顾问设置，可用 --set-level 重新保存。") from None
    if not isinstance(configuration, dict) or type(configuration.get("level")) is not int:
        raise ValueError("顾问设置格式无效，可用 --set-level 重新保存。")
    return parse_level(configuration["level"])


def write_level(level):
    target = settings_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=target.parent, encoding="utf-8", delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump({"level": parse_level(level)}, file)
            file.write("\n")
            file.close()
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)


def request_text(question, level, phase):
    name, delegation = LEVELS[level]
    return (
        f"{question}\n\n"
        f"本轮采用『{name}』。{delegation}\n"
        f"{PHASES[phase]}\n"
        "请用自然语言或 Markdown 回复。当地执行者会核对证据、权限和实际结果；"
        "你只能使用本次提供的信息，请区分建议、待验证的假设和已知事实。"
    )

