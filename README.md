# Agy Mini

把已登录的网页版 Gemini 接到本地项目：无需 API Key，不写凭据，每次改文件或跑测试先看 diff 和命令，点确认才执行。

<details>
<summary>English TL;DR</summary>

Agy Mini connects your signed-in Gemini web session to local project files through a Chrome/Edge side panel and a zero-dependency Python loopback server (`127.0.0.1:8765`) with a one-time pairing code. Every file edit or check command shows a diff or exact command and waits for your click. It also includes `/gemini-advisor` for Claude Code (`127.0.0.1:8766`), letting Gemini act as a plain-text consulting brain while your local model keeps full tool control — no API key required. Windows 10/11, Chrome 116+ / Edge, Python 3.10+, MIT licensed.

</details>

## 为什么做 Agy Mini

订阅 Google AI Pro 后，出现了一个很现实的额度错位：

- **Antigravity 额度吃紧**：高强度编码时，Agent 额度很快见底。
- **AI Studio 赠金另有用途**：Pro 附赠的 API 额度需要留给其他场景，不想消耗在日常开发流里。
- **网页版额度长期闲置**：Gemini 网页版与 Antigravity 独立计量，日常纯聊天用不完，每月白白浪费。

另一方面，网页版强模型的能力边界远不止闲聊。方案规划、疑难拍板、结果复核这类重推理任务，本质上只需要高质量的文本往返，未必非要走 API。

Agy Mini 试图用最小代价把这份闲置额度接进本地工作流，提供两条零 API Key 的链路：

1. **外脑顾问链路（`/gemini-advisor`）**：本地编码代理负责写代码和跑测试，遇到规划、决策、审查节点时，把上下文发给网页版 Gemini 征求意见。
2. **本地文件链路**：通过浏览器扩展与本机回环 HTTP，让网页版 Gemini 直接读取和修改本地项目文件。

名字里的 **Agy** 是 Antigravity 的缩写，**Mini** 意为轻量原型。它不打算取代现有编码工具，只解决一个具体问题：让用不完的网页模型，顺手分担一部分 Agent 工作。

## 两条独立链路

- **链路① 侧边栏文件工具**：在 Gemini 网页侧边栏发任务 → Gemini 每轮返回一个白名单 JSON 动作（`list_files` / `read_file` / `search_text` / `create_file` / `replace_text` / `run_check` / `done`）→ 扩展调本机 HTTP 执行 → 结果自动回传。
- **链路② Claude Code 顾问（`/gemini-advisor`）**：Claude Code 经本机一次性桥（`127.0.0.1:8766`）向新开的 Gemini 网页对话请教，只取纯文本建议；本地执行与验收仍由 Claude Code 完成。执行端模型与供应商不受限（可接千问、DeepSeek 等），即「网页大模型出脑、本地小模型跑手」。

环境要求：Windows 10/11、Chrome 116+ 或 Edge（MV3）、Python 3.10+（本地服务仅使用标准库，零第三方依赖）。

## 快速开始（链路①：侧边栏文件工具）

1. 双击 `Start-Agy-Mini.cmd`，保持窗口开启，复制终端里的 `Pairing code`。
2. 打开 `edge://extensions`（或 `chrome://extensions`），开启开发者模式 → **加载已解压的扩展程序** → 选择 `extension` 文件夹。
3. 打开 [gemini.google.com/app](https://gemini.google.com/app) 正常登录，点开 Agy Mini 侧边栏。
4. 粘贴配对码 → 连接 → 选择项目文件夹（可直接用内置 `demo-project`，内含一个 `add` 函数 bug 供验收）。

示例任务（直接复制到侧边栏）：

> 读取 calculator.py 和 test_calculator.py，修复 add 的错误，再运行 unittest。如果测试通过，给出修改摘要。

说明：侧边栏支持 Markdown 渲染、工具块折叠、待确认项自动展开。每轮自动接收最多等待 3 分钟，超时可手动读取或粘贴 JSON。

## Claude Code 顾问（链路②：`/gemini-advisor`）

### 安装与调用

1. 在 Edge（或 Chrome）加载 `extension`，允许连接 `127.0.0.1:8766`。
2. 运行 `Setup-Windows.cmd` 或 `Setup-Windows.ps1` 一键安装技能（支持 `CLAUDE_CONFIG_DIR`、`-DefaultLevel`、`-ReplaceExisting` 哈希保护），或手动将技能放到 `~/.claude/skills/`，然后重开 Claude Code 会话。
3. 在会话中输入：

```text
/gemini-advisor 请 Gemini 先比较两个方案，再实现并验证推荐方案。
```

### 协作档位与参数

| 档位 | 名称 | 分工方式 |
| --- | --- | --- |
| `1` | 按需请教 | Gemini 仅针对难点给出第二意见 |
| `2` | 共同规划（默认） | 共同定分工、主方案与验收条件 |
| `3` | 顾问主导 | 顾问按证据决定改什么、怎么验，本地执行者落实 |

- 档位控制：`--level <1|2|3>` 单次覆盖；`--set-level` / `--show-level` 写入或查看本机默认档位（存于 `%LOCALAPPDATA%\AgyMini`）。
- **会话续接**：`route` 咨询默认新开一个 Gemini 对话，回复末尾会带一行 `[[AGY_CHAT]] <path>`；同一任务后续 `decision` / `review` 加 `--chat <path>` 即回到同一对话继续问——Gemini 看得见自己上一轮的方案，无需重述前情，也省去重复的上下文开销。新任务或需要全新视角时省略 `--chat` 即可（不隐式复用，任务之间天然隔离）。
- 备用模式：`--manual` 窗口手动收发；`--api` 走官方 Gemini API（独立计量）。`--chat` 仅 agy 模式支持。

### 环境变量

| 变量名 | 作用 |
| --- | --- |
| `AGY_ADVISOR_LEVEL` | 指定默认顾问档位（`1` / `2` / `3`） |
| `AGY_ADVISOR_BROWSER` | 切换浏览器（默认 Edge，设为 `chrome` 切 Chrome） |
| `AGY_ADVISOR_ACCOUNT` | 指定 Gemini 网页多账号（`/u/` 后的数字） |
| `AGY_GEMINI_API_KEY` | `--api` 模式使用的官方 API Key |
| `AGY_GEMINI_MODEL` | `--api` 模式使用的模型名 |
| `CLAUDE_CONFIG_DIR` | `Setup-Windows` 安装脚本使用的 Claude 配置目录 |

## 安全设计

- **确认制**：改文件与跑检查前均展示 diff 或完整命令，点击确认才执行；采用一次性票据，预览后若文件被外部改动则自动作废。
- **仅回环监听**：本地服务仅监听 `127.0.0.1`（`8765` / `8766`），配对码每次启动重新生成，校验 `Origin` + `token`。
- **最小暴露**：仅限 UTF-8 文本、单文件 ≤ 90KB；自动隐藏 `.env`、`.git`、`node_modules` 及密钥后缀文件；不跟随符号链接与目录联接。
- **检查白名单**：仅允许 `unittest`、`pytest`、`git_diff_check`、`npm_test`，45 秒超时，回传末尾 8KB 输出。
- **顾问隔离**：`/gemini-advisor` 只返回纯文本建议，路径、权限与实际结果仍由 Claude Code 核对，原有权限确认不被绕过。

## 已知限制与边界

- **执行约束**：单会话串行、每任务最多 12 轮、任务期间目录锁定。
- **平台与版式依赖**：仅支持 Windows 10/11 与 Chromium 系浏览器；网页自动化依赖 Gemini 网页版式，改版后需更新扩展。
- **本地代码风险**：检查命令以当前账号权限运行项目内代码，建议先在可信副本上验证。
- **数据出站**：回传的源码与命令输出会作为聊天内容发送给 Google，请遵循 Google 网页条款与用量规则。
- **进程与状态**：关闭启动窗口即停止服务；关闭侧边栏会丢失 UI 状态并使未确认操作失效，但不撤销已完成的修改，重启后换新配对码继续。

## 仓库结构

```text
agy-mini/
├── local_tools.py                 # 零依赖本地 HTTP 工具服务
├── Start-Agy-Mini.cmd             # 启动本地服务并生成一次性配对码
├── Setup-Windows.cmd              # Windows 技能一键安装入口
├── Setup-Windows.ps1              # PowerShell 技能安装脚本（支持哈希保护与默认档位）
├── extension/                     # Chrome/Edge MV3 扩展
├── claude-advisor/
│   └── gemini-advisor/            # Claude Code /gemini-advisor 技能目录
├── demo-project/                  # 验收示例项目（内置 add 函数 bug）
├── tests/                         # 回环协议回归测试（免联网、免浏览器）
└── AGENTS.md                      # 面向编码 Agent 的迁移指南
```

本地验证两条链路的服务端协议（无需打开浏览器）：

```text
python tests/test_local_tools.py     # 文件工具链路 28 项
python tests/test_advisor_bridge.py  # 顾问桥协议 16 项
```

## 常见问题

- **需要 Gemini API Key 吗？** 不需要，默认复用浏览器已登录的网页版 Gemini；仅使用 `/gemini-advisor --api` 时才需设置 `AGY_GEMINI_API_KEY`。
- **关掉启动窗口或侧边栏会怎样？** 关启动窗口会停止服务，未确认操作失效，已完成的文件修改不会被撤销；重启服务并粘贴新配对码即可继续。
- **支持哪些浏览器？** Chrome 116+、Edge 及其他 Chromium 内核浏览器均可；`/gemini-advisor` 默认用 Edge，设 `AGY_ADVISOR_BROWSER=chrome` 可切 Chrome。

## License

MIT © 2026
