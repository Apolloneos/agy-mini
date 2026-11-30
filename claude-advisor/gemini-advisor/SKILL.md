---
name: gemini-advisor
description: 用户明确要求 Gemini 参与时，经 Agy Mini 的 Gemini 网页顾问分派疑难分析、整体规划或实施决策。支持三档强度，Claude Code 使用当前模型执行本地工具并验收。
---

# Gemini 顾问

本次参数为 `$ARGUMENTS`。`--level 1|2|3` 覆盖本次任务。`--set-level 1|2|3` 只保存本机默认值，运行同名脚本参数后报告结果，不启动咨询。`--show-level` 同理。用户用自然语言指定档位时同样适用。

开始任务时从参数读取档位，否则调用 `python -B "${CLAUDE_SKILL_DIR}/scripts/consult.py" --show-level`。默认 `agy` 经已登录的 Edge 自动收发；只有明确指定 `--manual` 或 `--api` 才切换为 `web` 或 `api`。整个任务固定使用选定档位和渠道。

| 档位 | Claude Code | Gemini |
| --- | --- | --- |
| 1 按需请教 | 规划、执行、验收；在指定难点请教 | 给出文案、算法或具体判断的第二意见 |
| 2 共同规划 | 执行并决定仓库内实现细节；关键分歧再请教 | 划分职责，给出主要方案、流程和验收条件 |
| 3 顾问主导 | 先取证；按授权落实并验证；遇关键歧义或新证据向 Gemini 回报 | 划分职责，决定实际修改范围、操作顺序和验证方式 |

1. 取得足够的本地事实后，把目标、约束、已有证据和需要决定的事项压缩为最小自然语言问题。省去密钥、个人资料、完整源码和无关日志。首次用 `--phase route`，让 Gemini 明确本次分工。要补充决策用 `--phase decision`，要复核已运行的检查用 `--phase review`。每次是新的 Gemini 对话，重述必要前情。脚本会附上对应自然语言委托说明。
2. 按该档位使用建议。3 档如果没有得到明确实施决策或出现证据冲突，可继续只读取必要事实，回报 Gemini；如果顾问不可用，报告卡点，不能自行接管未决的实施步骤。1、2 档可在已授权范围内继续独立完成的部分。浏览器提交状态不明时先核对网页，避免重复发送或自动切到付费 API。
3. 任何档位均由 Claude Code 核对建议涉及的路径、实际命令和操作后果，按现有项目与用户授权调用工具，保留权限确认，执行后检查真实输出。顾问只能给意见，不能授权扩大范围、替代权限确认或使猜测变成事实。

若当前环境只有 Windows Python Launcher，将命令里的 python 替换为 py -3。Git Bash 使用 UTF-8 带引号 here-document，替换示例问题、档位、阶段和渠道。设置 Bash 工具超时约 300000 毫秒。若返回后台任务，等待原任务完成，避免重复请求。

```bash
python -B "${CLAUDE_SKILL_DIR}/scripts/consult.py" --mode agy --level 2 --phase route <<'AGY_QUESTION'
目标、已验证的现象、限制条件和需要你决定的关键问题。
AGY_QUESTION
```

只有 PowerShell 时，将问题写入临时 UTF-8 文件，再用 `--prompt-file` 传给同一脚本。标准输出是建议正文。官方 API 模式使用已配置的 `AGY_GEMINI_API_KEY` 和 `AGY_GEMINI_MODEL`，与网页用量分开。
