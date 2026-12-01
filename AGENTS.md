# AGENTS.md — Agy Mini 迁移指令

> **定位声明**：本文档面向负责在新电脑上执行安装与验收的编码 Agent（Claude Code / Codex 等）。请严格按步骤执行，不得跳步、不得越权。人类日常用法见 `README.md`。

## 1. 权限边界与红线

- **必须由用户亲手完成**：Google 账号登录、验证码、管理员权限授权、浏览器确认弹窗、侧边栏配对与选择文件夹、改文件/跑检查确认弹窗、自选 Claude Code 供应商（如千问/DeepSeek/CC Switch）。
- **Agent 严禁行为**：
  - 不得代填任何凭据、密码或验证码，不得绕过确认弹窗。
  - 不得迁移供应商配置、API Key、浏览器资料、Cookie、对话记录或私有仓库。
  - 不得将 CLI 顾问链路描述为“可自动修改文件”（该链路仅回传文本建议，由 Claude Code 按原有权限执行）。

## 2. 目录结构与发布纪律

| 路径 | 职责 |
|---|---|
| `extension/` | 浏览器扩展源码 |
| `local_tools.py` + `Start-Agy-Mini.cmd` | 网页文件工具服务（监听 `127.0.0.1:8765`） |
| `claude-advisor/gemini-advisor/` | Claude Code 技能源：`scripts/consult.py`（入口）、`advisor_bridge.py`（一次性网页顾问桥 `127.0.0.1:8766`）、`delegation.py`（三档委托与提示词） |
| `codex-advisor/gemini-advisor/` | Codex 技能源（与 Claude Code 同步三档机制，含 `agents/openai.yaml` 与 `references/consultation.md`） |
| `demo-project/` | 验收示例项目（内置 `add` 函数种子 bug） |
| `Setup-Windows.ps1` / `Setup-Windows.cmd` | Windows 安装脚本 |
| `tests/` | 回环协议回归测试（`python tests/test_local_tools.py`、`python tests/test_advisor_bridge.py`，免联网免浏览器） |
| `tools/probe-attach.js` | 多模态探针：粘贴到 Gemini 页 DevTools Console 运行，验证程序化图片注入可行性 |
| `README.md` | 人类阅读文档 |

- **发布纪律**：迁移包仅包含程序、文档与演示文件；严禁包含运行日志、配对码、账号、密钥或项目私有文件。

## 3. 安装步骤

1. **检查基础依赖**
   - 核验系统为 Windows，且已安装 Python 3.10+、Edge/Chrome、Claude Code（可复用已有安装）。
   - **通过条件**：上述四项均可用。
   - **失败处理**：缺件时列出官方安装来源，等待用户安装完成后继续；不要假定本包自带运行时。
2. **运行安装脚本**
   - 在本目录执行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup-Windows.ps1`，将技能安装至 `<配置目录>/skills/gemini-advisor`。
   - 可用参数：`-ClaudeConfigDirectory`（默认取 `CLAUDE_CONFIG_DIR` 或 `~/.claude`）、`-DefaultLevel 1|2|3`、`-ReplaceExisting`（哈希冲突时备份旧文件再覆盖）、`-OpenBrowserSetup`。
   - **通过条件**：脚本退出码为 0，目标目录生成 `SKILL.md` 与 `scripts/`。
   - **失败处理**：若报文件哈希冲突，先向用户展示差异并确认，再决定是否加 `-ReplaceExisting` 重跑；不要默默覆盖已有技能。
3. **配置环境变量并重载技能**
   - 按需设置：`AGY_ADVISOR_BROWSER=edge|chrome`（使用 Chrome 时必设，且要让启动 Claude Code 的进程携带该变量）、`AGY_ADVISOR_ACCOUNT`（Gemini 地址 `/u/` 后的数字）、`AGY_ADVISOR_LEVEL`。
   - 提示用户重开 Claude Code 会话或执行 `/reload-skills`。
   - **通过条件**：环境变量生效且新会话可识别 `gemini-advisor`。
4. **加载浏览器扩展（用户操作）**
   - 引导用户在已登录 Gemini 的 Edge/Chrome 配置中，以开发者模式加载 `extension/` 文件夹；若存在旧版，点击「重新加载」。浏览器要求交互确认、登录或管理员权限时交还用户。
   - 扩展会直接从该目录读取，安装后不要再移动或删除此目录。
   - **通过条件**：扩展成功启用且版本号与 `extension/manifest.json` 一致。

## 4. 验收清单（两条链路须分别验收）

完成以下检查；**任何未验收项必须在最终报告中明确标注，不得隐瞒或跳步**。

### 基础就绪
- [ ] 扩展已加载，且版本号与 `extension/manifest.json` 一致。
- [ ] `<配置目录>/skills/gemini-advisor` 下 `SKILL.md` 与 `scripts/` 完整就位。
- [ ] 运行 `consult.py --show-level` 可正常读取本机档位设置（`%LOCALAPPDATA%\AgyMini\advisor-settings.json`；`--set-level` 仅写设置，不调用模型）。

### 网页文件工具链路冒烟（`127.0.0.1:8765`）
- [ ] 启动 `Start-Agy-Mini.cmd`，用户在侧边栏输入配对码完成连接。
- [ ] 用户在侧边栏选择 `demo-project/` 目录。
- [ ] 发送示例任务：`读取 calculator.py 和 test_calculator.py，修复 add 的错误，再运行 unittest。如果测试通过，给出修改摘要。`
- [ ] 验证「改文件/跑检查需点击确认」弹窗生效；用户确认 diff 后测试通过。

### CLI 顾问链路冒烟（`127.0.0.1:8766`）
- [ ] 在 Claude Code 中执行 `/gemini-advisor --level 2 请 Gemini 建议如何验证示例中的加法错误`，验证仅回传文本建议，且后续操作由 Claude Code 按原有权限执行。
- [ ] 续接冒烟：用上一步回复末尾 `[[AGY_CHAT]]` 的路径执行 `consult.py --mode agy --chat <path> --phase decision`（问题只给新证据、不重述前情），确认消息发入同一 Gemini 对话且回复能承接上一轮。
- [ ] 若该机有多个 Google 账号，确认打开的是用户想用的账号路线。

没有可用登录或模型时，明确报告哪一步未验收，不要伪造验收结果。
