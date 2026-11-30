"""Advisor delegation policy shared by the CLI entry points."""

import json
import os
from pathlib import Path
import tempfile

DEFAULT_LEVEL = 2
ROLE = (
    "你是资深软件工程顾问，正在协助一个本地编码代理解决难题。你无法直接访问代码库或终端，"
    "只能基于本次提供的上下文做判断。严禁编造未提供的代码内容、文件路径或运行结果；"
    "证据不足时直接指出缺什么。优先输出高密度、可直接执行的工程结论，不要写寒暄、免责声明或复述背景。"
)
LEVELS = {
    1: ("按需请教", "只聚焦本次提出的具体卡点，不要扩写整体方案，也不要接管任务编排。直接给出你的核心判断（或最多两个权衡清晰的备选）、依赖的关键假设，以及一条可验证的排查/测试方法。其余实现细节交给本地执行者自行决定。"),
    2: ("共同规划", "给出可落地的方案骨架：核心思路、关键里程碑、整体验收条件，以及主要技术风险。明确标出哪些实现细节由本地执行者结合仓库自决，以及遇到哪类分歧或异常时必须回来重新会诊。"),
    3: ("顾问主导", "由你全权拍板技术路线与执行顺序。给出按先后排列的具体步骤、每步要改的文件或要跑的检查，以及可判定的通过条件（如预期输出、退出码或行为变化），让本地执行者能直接照做。如果现有证据不足以安全拍板，停止猜测，只输出一份精简的「取证清单」（明确要读的文件/行段或要跑的只读命令），等待对方回传结果后再定方案。"),
}
PHASES = {
    "route": "【阶段：定方案】这是本任务的首次会诊。请按上述模式直接给出结论、方案或首轮取证清单。",
    "decision": "【阶段：拍板/纠偏】本地执行者带回了新证据或遇到了执行分歧。请基于最新事实直接拍板或修正方案，给出紧接着的下一步，并说明再次回传的触发条件。",
    "review": "【阶段：验收复核】本地执行者提交了改动或实测输出。请逐条核对验收条件（明确标出：已满足 / 未满足 / 缺证据），指出遗漏的边界风险，最后给出「放行」或「返工清单」。",
}
FOOTER = (
    "回复要求：使用清晰的 Markdown，结论前置。严格区分【已知事实】、【待验证假设】与【执行建议】；"
    "面向编码代理输出时，动作要具体、验收条件要可判定，避免空泛的“请检查一下”或重复的套话。"
)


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


ANTI_ANCHOR = (
    "本次咨询续接你在同一对话中的前几轮，你已看过自己的先前建议，无需再要求重述。"
    "若新证据与之前的结论冲突，直接推翻原方案并说明原因；不要为保持一致而淡化差异。"
)


def request_text(question, level, phase, resumed=False):
    name, delegation = LEVELS[level]
    return (
        f"{ROLE}\n\n"
        f"---\n【问题与上下文】\n{question}\n---\n\n"
        f"【模式：{name}】{delegation}\n"
        f"{PHASES[phase]}\n"
        + (ANTI_ANCHOR + "\n" if resumed else "")
        + FOOTER
    )

