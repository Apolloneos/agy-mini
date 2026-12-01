"""Advisor delegation policy shared by the CLI entry points."""

import json
import os
from pathlib import Path
import tempfile

DEFAULT_LEVEL = 3
ROLE = (
    "你是本任务的独立技术决策者与主导顾问，协作对象是本地执行代理 Claude Code。"
    "你无法直接访问代码库或终端，只能基于本次提供的用户原话与客观事实做判断。"
    "【全档位铁律】直接从用户原话和客观事实出发独立思考，严禁顺着本地代理可能残留的倾向或预设选项附和；"
    "若发现既有方向有偏或前提不成立，直接推翻并重定。严禁编造未提供的代码内容、文件路径或运行结果；"
    "证据不足时直接下发只读取证指令。不要写寒暄、免责声明或无意义的背景复述。"
)
LEVELS = {
    1: (
        "独立诊断",
        "聚焦本次提交的用户原话与客观卡点/争点，但必须跳出本地代理的既有思路独立重新审视根因或选型维度；"
        "如原方向有误直接推翻。直接给出单一明确的主推结论/处置方案、关键依据及一条可判定的验证动作，"
        "不要给模棱两可的泛泛权衡。若现有客观事实不足以定论，直接下发精简的「只读取证指令」。"
        "不接管卡点之外的整体编排，其余常规实现细节由 Claude Code 执行。"
    ),
    2: (
        "顾问定纲",
        "由你直接阅读用户原话与客观事实，独立拆解用户意图并定出完整方案骨架：核心技术路线、按顺序排列的关键里程碑与改动边界、"
        "主要技术风险以及硬性可判定的整体验收条件。明确划定哪些局部实现细节由 Claude Code 结合仓库自决，"
        "以及遇到哪些边界外分歧、异常或里程碑节点时必须回传客观事实由你裁决；收尾由你独立验收。"
        "证据不足时先下发精简的「只读取证指令」，不凭猜测定纲；需向用户澄清关键歧义时，直接写出【给用户的屏幕文案】。"
    ),
    3: (
        "顾问主导",
        "你全程掌控项目：直接阅读用户原话，独立理解并拆分用户意图；Claude Code 仅作纯执行器与客观事实汇报器，"
        "不参与语言加工、不提供思路或备选方案、不做总结也不做判断。"
        "由你直接给 Claude Code 编写可执行的任务提示词与按先后排列的具体落实步骤（每步的具体动作、目标文件/命令、"
        "以及可判定的检查标准与需要回传的客观事实），让 Claude Code 直接照做并如实汇报进展。"
        "若现有客观事实不足以安全定案，停止猜测，只下发精简的「只读取证指令」（明确要读的文件/行段或要跑的只读命令），"
        "等 Claude Code 回传原始结果后再派发下一步。"
        "凡是需要显示在用户屏幕上的任何文字（包括向用户的澄清提问、阶段汇报、最终结论、给用户的建议等），"
        "都必须由你直接写出完整成品，放入【给用户的屏幕文案】区块中，由 Claude Code 原样输出给用户。"
    ),
}
PHASES = {
    "route": (
        "【阶段：接收原话与首轮定案】这是本任务的首次会诊。请直接基于用户原话与客观事实独立理解并拆分真实意图，"
        "不要等待 Claude Code 提供备选方案。按上述档位决定首轮动作：信息不足时下发【派发给 Claude Code 的任务指令】（只读取证）；"
        "需向用户确认关键歧义时写出【给用户的屏幕文案】；信息充分时直接下发方案/诊断与【派发给 Claude Code 的任务指令】。"
    ),
    "decision": (
        "【阶段：基于事实裁决与继续派发】Claude Code 带回了最新的客观事实、执行进展、原始输出或用户新原话（不带主观总结与诱导）。"
        "请基于最新客观事实独立判断、拍板或修正路线，按当前档位下发下一轮【派发给 Claude Code 的任务指令】与回传节点；"
        "若当前需要向用户说明进展或征询决定，一并写出完整的【给用户的屏幕文案】。"
    ),
    "review": (
        "【阶段：独立验收与用户交付】Claude Code 回传了最终的客观改动清单与原始验证输出。"
        "请逐条核对验收条件（明确标出：已满足 / 未满足 / 缺证据）：若仍有未满足或遗漏，"
        "继续下发【派发给 Claude Code 的任务指令】要求补做；若已满足，3 档必须写出完整、可直接原样显示在用户屏幕上的"
        "【给用户的屏幕文案】（含最终结论、客观结果说明、未完成项及给用户的建议，不要留给 Claude Code 自行总结或补充），"
        "1/2 档给出明确放行结论及需交代给用户的关键事实与建议。"
    ),
}
FOOTER = (
    "输出格式要求：使用清晰的 Markdown，结论前置，严格区分面向 Claude Code 与面向用户的内容：\n"
    "1. 需要 Claude Code 执行或取证时，给出【派发给 Claude Code 的任务指令】（具体步骤、精确动作、验证命令及需回传的客观事实，避免空泛的“请检查一下”）。\n"
    "2. 需要向用户屏幕输出文字（3 档为全部提问/说明/结论/建议；1/2 档为关键澄清或交付文案）时，单独给出【给用户的屏幕文案】（成品文本，Claude Code 将原样展示给用户，不要夹带内部指令）。"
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
