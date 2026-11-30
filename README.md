# Agy Mini

**让已登录的网页版 Gemini 长出本地的手** —— 无需 API Key，在浏览器侧边栏里让 Gemini 读写你的项目、修复代码、运行测试；每一次修改都先看差异，确认后才执行。

<details id="tldr-en"><summary>English TL;DR</summary>

Agy Mini lets the **web version of Gemini** (gemini.google.com, already logged in, no API key) operate on your local project through a Chrome/Edge side panel. A tiny local Python server exposes file tools (list / read / search / create / patch / run checks) over loopback HTTP with a one-time pairing code. Every mutation shows a diff or the exact command and waits for your click before executing. v0.5 also adds a **Claude Code skill**: `/gemini-advisor` uses the Gemini web page as an external consulting brain while your own (possibly small, local-provider) model keeps full control of the tools — a "big brain + local hands" combo at zero API cost. Windows only, prototype scope, MIT licensed.
</details>

## 它解决什么问题

网页版 Gemini 只能聊天，碰不到你的本地文件；而 API 要密钥、要付费、还常要科学上网。Agy Mini 用一条不写任何凭据的本机回环链路把两者接起来：**大脑在浏览器里照常登录，手在你自己的电脑上，每一步可见、可控、可否决。**

项目包含两条可以独立使用的链路：

| 链路 | 入口 | 做什么 |
| --- | --- | --- |
| ① 网页文件工具 | 浏览器侧边栏 | Gemini 提议 → 你看 diff/命令 → 点确认 → 本地执行并回传结果 |
| ② Claude Code 顾问 | `/gemini-advisor` 技能 | Claude Code 把疑难问题发给 Gemini 网页要建议，本地执行与验收仍由 Claude Code（可接千问、DeepSeek 等任意供应商）完成 |

两条链路组合起来就是一套现代 Agent 组合拳：**网页端大模型出规划，本地小模型跑执行**，全程不依赖 API Key。

## 快速开始（链路①：网页文件工具）

需要 Windows、Chrome 或 Edge、Python 3.10+。

1. 双击 **`Start-Agy-Mini.cmd`**，保留启动窗口，复制 `Pairing code` 后面的值。
2. 在 `edge://extensions`（或 `chrome://extensions`）启用「开发者模式」→「加载已解压的扩展程序」→ 选择本目录下的 **`extension`** 文件夹。
3. 打开 [Gemini](https://gemini.google.com/app) 照常登录，从扩展菜单点开 **Agy Mini** 侧边栏。
4. 粘贴配对码 →「连接」→「选择文件夹」。可以直接选同目录的 **`demo-project`**（内置一个 `add` 函数 bug）。

第一次任务可以发这句：

> 读取 calculator.py 和 test_calculator.py，修复 add 的错误，再运行 unittest。如果测试通过，给出修改摘要。

发送后 Agy Mini 自动等待 Gemini 回复、回传文件读取结果；**修改文件与运行检查会先显示差异或实际命令，点击确认后才执行**。

自动接收每轮最多等待 3 分钟。超时后可「手动读取回复」，或把 Gemini 的 JSON 代码块粘贴回侧边栏；登录中断、网页改版或输入框被草稿占用时，可用「复制待发送内容」手动发送。

## Claude Code 的 Gemini 顾问（链路②）

1. 在你登录 Gemini 的 Edge 配置中加载/重新加载 `extension`，允许扩展连接 `127.0.0.1:8766`。
2. 把 `claude-advisor/gemini-advisor` 安装到 `~/.claude/skills/`（或直接运行 **`Setup-Windows.ps1` / `Setup-Windows.cmd`**），然后重开 Claude Code 会话。
3. 发起咨询：

```
/gemini-advisor 请 Gemini 先比较两个方案，再实现并验证推荐方案
```

Agy Mini 会打开顾问状态页并新建一个 Gemini 对话，回复自动交回 Claude Code；Claude Code 继续用它自己的模型和权限执行本地操作。

**三档介入强度**（`--level 1|2|3`，`--set-level` 保存默认）：

| 档位 | Gemini 的职责 | 本地执行者的职责 |
| --- | --- | --- |
| 1 按需请教 | 对某个难点给第二意见 | 主导规划、执行和验收 |
| 2 共同规划（默认） | 定分工、主方案、流程与验收条件 | 决定实现细节并执行，有分歧再问 |
| 3 顾问主导 | 根据本地证据决定改什么、按什么顺序、怎么验 | 取证、核对权限、执行验证，歧义回报 |

备用通道：`--manual` 弹出窗口手动收发；`--api` 使用 `AGY_GEMINI_API_KEY` 走官方 API 独立计量。多 Google 账号可设 `AGY_ADVISOR_ACCOUNT`，非 Edge 浏览器设 `AGY_ADVISOR_BROWSER=chrome`。

## 安全设计

- **确认制**：新建、替换、运行检查都必须先在侧边栏看到 diff 或完整命令，点击确认才执行；确认票据一次性，文件在预览后被改动则自动作废。
- **只监听本机**：本地工具仅绑定 `127.0.0.1`（文件工具 8765，顾问桥 8766），配对码每次启动重新生成，请求需携带正确的扩展 Origin 与令牌。
- **最小暴露**：仅 UTF-8 文本、单文件 90 KB 上限；`.env`、`.git`、`node_modules`、密钥后缀等自动隐藏；不跟随符号链接、目录联接等重解析点；检查命令白名单（`unittest` / `pytest` / `git_diff_check` / `npm_test`），超时 45 秒强制终止。
- **顾问链路只回文本**：`/gemini-advisor` 的网页结果只是建议，不会被当作命令执行；路径、权限与实际结果仍由 Claude Code 核对，原有权限确认不会被绕过。

## 已知限制（原型范围）

- 单会话、串行执行，每个任务最多 12 个模型回合；任务期间项目目录锁定。
- 仅支持 Windows + Chrome/Edge 的组合；网页自动化依赖 Gemini 当前版式，改版可能需要更新扩展。
- 运行任务时请保持侧边栏打开；切换标签页或对话时侧边栏会提示并暂停。
- 检查命令以当前账号权限运行项目内代码，请先用可信的仓库副本验证。
- 文件工具的源码与命令输出在回传时会作为聊天内容发送给 Google；使用网页模式须遵循 Google 的网页访问条款与用量规则。

## 仓库结构

```
agy-mini/
├── local_tools.py          # 本地文件工具服务（标准库，零依赖）
├── Start-Agy-Mini.cmd      # 链路① 启动器（打印配对码）
├── Setup-Windows.ps1|cmd   # 一键安装顾问技能到 Claude Code
├── extension/              # Chrome/Edge MV3 扩展（侧边栏 + 顾问桥）
├── claude-advisor/
│   └── gemini-advisor/     # Claude Code 技能（/gemini-advisor）
├── demo-project/           # 带种子 bug 的验收示例
└── AGENTS.md               # 迁移/重装指南（也适合交给 Agent 阅读）
```

## 迁移到另一台电脑

解压发布包（Releases 页的 Portable zip）到长期位置：双击 `Setup-Windows.cmd` 或让编码 Agent 阅读 `AGENTS.md` 完成配置。浏览器登录与模型供应商凭据需在新电脑重新设置，本包不包含任何账号、密钥或浏览器数据。

## FAQ

**Q：需要 Gemini API Key 或订阅吗？** 不需要，用的就是你已登录的网页会话。付费 API 只是可选备用通道。
**Q：为什么叫 Agy Mini？** 名字里的 agy 取自 Antigravity 的常见缩写——把「模型真正操作工具」的 agent 工作流，迷你化到已登录的网页版 Gemini 上。
**Q：侧边栏和启动窗口关了怎么办？** 关闭启动窗口会停止本地工具并中止任务，未确认的操作全部失效；重开窗口、换新配对码即可继续新任务。
**Q：支持 VS Code / 其他浏览器吗？** 任何 Chromium 系内核 + `chrome://extensions` 载入均可（Chrome、Edge、Brave、Chromium 系国产浏览器）；顾问模式默认找 Edge，可环境变量切 Chrome。

## License

[MIT](LICENSE)
