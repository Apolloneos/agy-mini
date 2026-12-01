# Agy Mini

把已登录的网页版 Gemini 接到本地项目：无需 API Key，不写凭据，每次改文件或跑测试先看 diff 和命令，点确认才执行。

> 早期原型：一条让网页端 Gemini 参与本地工作的新思路，实用性有待实战检验。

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

所有档位均遵循**去诱导、直传用户原话与客观事实**原则：严禁本地代理把用户意图改写或包装成带倾向性的备选方案让 Gemini 盖章，由 Gemini 独立思考、必要时直接推翻本地既有思路。

| 档位 | 名称 | 分工方式 |
| --- | --- | --- |
| `1` | 独立诊断 | 直传原话与客观卡点，Gemini 独立定根因与主推方案（可推翻原思路），本地代理落地验证 |
| `2` | 顾问定纲 | Gemini 直接读用户原话独立定技术路线、实施顺序、改动边界与硬性验收条件，本地代理落实局部细节并回传客观事实 |
| `3` | 顾问主导（默认） | Gemini 全程掌控项目、派发具体任务提示词与落实步骤，并撰写全部显示在用户屏幕上的文字（提问、结论、建议）；本地代理仅做纯客观执行与事实汇报 |

- 档位控制：`--level <1|2|3>` 单次覆盖；`--set-level` / `--show-level` 写入或查看本机默认档位（存于 `%LOCALAPPDATA%\AgyMini`）。
- **会话续接**：`route` 咨询默认新开一个 Gemini 对话，回复末尾会带一行 `[[AGY_CHAT]] <path>`；同一任务后续 `decision` / `review` 加 `--chat <path>` 即回到同一对话继续问——Gemini 看得见自己上一轮的方案，无需重述前情，也省去重复的上下文开销。新任务或需要全新视角时省略 `--chat` 即可（不隐式复用，任务之间天然隔离）。
- 备用模式：`--manual` 窗口手动收发；`--api` 走官方 Gemini API（独立计量）。`--chat` 仅 agy 模式支持。
- **图片附件**：`--image <路径>`（可重复）让顾问看本地图片；`--screenshot` 直接全屏截取 CLI 报错现场。图片经扩展注入输入框、与问题同发，续接对话中顾问可继续引用。≤4 张、单张 ≤10MB；图片内容同样会发送给 Google，截屏前注意画面隐私。

### 环境变量

| 变量名 | 作用 |
| --- | --- |
| `AGY_ADVISOR_LEVEL` | 指定默认顾问档位（`1` / `2` / `3`） |
| `AGY_ADVISOR_BROWSER` | 切换浏览器（默认 Edge，设为 `chrome` 切 Chrome） |
| `AGY_ADVISOR_ACCOUNT` | 指定 Gemini 网页多账号（`/u/` 后的数字） |
| `AGY_GEMINI_API_KEY` | `--api` 模式使用的官方 API Key |
| `AGY_GEMINI_MODEL` | `--api` 模式使用的模型名 |
| `CLAUDE_CONFIG_DIR` | `Setup-Windows` 安装脚本使用的 Claude 配置目录 |

## 使用示例

### 链路①：侧边栏驱动 Gemini 操作本地项目

**1. 跨文件排查并修复 bug（测试闭环）**

> 在 demo-project 里搜索报错相关的函数，定位原因并修复，最后跑测试验证。

预期：模型先用 `search_text` / `read_file` 定位问题；改文件前弹 diff 确认框，点击确认才写入；随后弹 `unittest` 命令确认框，通过后 `done` 汇报结果。

**2. 读代码补写测试与说明文档**

> 读取这个 Python 工具库里的核心文件，补写边界条件测试，并整理一份简明接口说明。

预期：`list_files` → `read_file` 摸清结构后，用 `create_file` 提议写入测试与文档（新建同样需确认），最后可申请 `pytest` 验证新增用例。

**3. 只问项目问题（不碰文件）**

> 帮我梳理这个笔记目录的整体结构和核心内容，不要修改任何文件。

预期：只执行只读动作（列目录 / 读取 / 搜索），直接以 `done` 返回 Markdown 答案，全程无写入弹窗。

**4. 拒绝过大改动后自行调整策略**

> 重构当前目录的解析逻辑，把重复代码抽成公共函数。

预期：`replace_text` 弹出 diff 供确认；觉得改动过大可点拒绝，模型会收窄方案再试（每任务最多 12 轮）；改完可跑 `git_diff_check` 复核全部变更。

### 链路②：Claude Code 呼叫网页 Gemini 当外脑

**5. 高风险重构前由顾问定纲（2 档）**

```text
/gemini-advisor --level 2 准备拆分这个模块的职责，请先给出改动骨架和风险点。
```

预期：新开一个 Gemini 对话完成咨询，顾问返回纯文本方案，末尾附 `[[AGY_CHAT]] <path>` 句柄；代码改动仍由 Claude Code 按原有权限确认执行。

**6. 续接同一对话拍板与验收（3 档）**

```text
/gemini-advisor --level 3 --phase decision --chat <path> 附上最新报错与复现证据，请拍板改什么、怎么验。
```

预期：回到上一轮同一个 Gemini 对话（无需重述前情），Gemini 看得见自己先前的方案并直接在其上修正；本地改完后再用 `--phase review --chat <path>` 提交实测输出求独立验收。

**7. 架构选型独立诊断（1 档）**

```text
/gemini-advisor --level 1 这两种方案在当前体量下各有什么利弊？
```

预期：聚焦卡点给判断与验证办法，不接管整体编排；跨任务省略 `--chat` 即天然新开。

### 组合拳：外脑定方案 + 本地执行落地

**8. 顾问拍板方案，侧边栏照单执行**

先在 Claude Code 里用 `/gemini-advisor --level 3` 谈好重构步骤与验收条件（同任务用 `--chat` 续接 decision / review 阶段），再打开侧边栏让 Gemini 按该方案在项目目录里逐步落实：每次改动都有 diff 确认，最后用 `run_check` 对照验收条件闭环。网页大模型负责想，本地负责跑和查——执行端只是小模型也能安全走完整个流程。

> 边界回顾：链路①仅处理所选目录内 ≤90KB 的 UTF-8 文本，自动隐藏 `.env` / `.git` / `node_modules`，不跟随符号链接；`run_check` 仅支持 `unittest`、`pytest`、`git_diff_check`、`npm_test`；链路②只回传文本建议，绝不自动改文件。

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

## 现状与展望

Agy Mini 仍处原型阶段，探索的是在额度错位下把网页端 Gemini 强模型引入本地工作流的新思路。目前仅跑通基础链路，实际是否好用、能否为本地 Agent 省下 token 与 API 消耗，尚待实战迭代与验证。

欢迎试用并提出问题： Issues 与 PR 都是这条思路的燃料。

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
├── codex-advisor/
│   └── gemini-advisor/            # Codex $gemini-advisor 技能目录
├── demo-project/                  # 验收示例项目（内置 add 函数 bug）
├── tests/                         # 回环协议回归测试（免联网、免浏览器）
├── tools/                         # 开发探针（如多模态注入可行性验证）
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
