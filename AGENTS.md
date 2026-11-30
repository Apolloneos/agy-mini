# Agy Mini 迁移指南

本目录是 Windows 迁移包。它包含两条可以独立使用的链路。Agy Mini 浏览器扩展可让 Gemini 提议并经确认执行有限的本地文件与检查操作。`gemini-advisor` 技能可让 Claude Code 使用 Gemini 网页作顾问，同时保留自己的模型、工具和权限。

## 新电脑上的安装流程

1. 把解压目录放到用户选定的长期位置。浏览器会直接从 `extension` 读取扩展，安装后不要再删除或移动该目录。检查 Windows、Python 3.10+、Edge 或 Chrome、Claude Code。已有可用依赖就复用。发现缺少的软件时，按官方来源安装或让用户完成必要安装。不要把这份迁移包假定为已经包含运行时。
2. 在本目录执行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup-Windows.ps1`。脚本按 `CLAUDE_CONFIG_DIR` 或当前用户的 `.claude` 安装技能。`-DefaultLevel 1|2|3` 可设置默认档位，省略则保留该电脑的既有选择。遇到版本冲突请先核对现有技能；只有用户确认要覆盖或明确要求升级时，运行 `-ReplaceExisting` 保存旧文件并升级。
3. 在用户日常使用并登录 Gemini 的 Edge 配置中打开 `edge://extensions`，启用开发者模式，加载本项目的 `extension` 文件夹。已有同一路径的 Agy Mini 时执行「重新加载」。能通过浏览器 UI 完成时直接完成；浏览器要求交互确认、Google 登录、验证码或管理员权限时请用户处理。正常登录即可，保留浏览器原有的身份验证和权限设置。使用 Chrome 时走 `chrome://extensions`，并让启动 Claude Code 的进程设置 `AGY_ADVISOR_BROWSER=chrome`。
4. 保留 Claude Code 现有供应商与工具权限。若新电脑还未配置千问、DeepSeek 等供应商，根据用户选择用 CC Switch 或现有方式设置，请用户通过相应界面提供凭据。安装脚本不迁移供应商配置、API Key、浏览器资料、Cookie、对话或仓库。
5. 请用公开的 `demo-project` 验收。网页文件工具路线运行 `Start-Agy-Mini.cmd`，在打开的 Gemini 网页旁打开侧边栏，用启动窗口里生成的配对码连接，再选中示例目录。Claude Code 顾问路线无需前一个终端，重开 Claude Code 或运行 `/reload-skills` 后，用 `/gemini-advisor --level 2 请 Gemini 建议如何验证示例中的加法错误`。确认 Gemini 回复回到 Claude Code。若该机有多个 Google 账号，检查打开的是用户想用的账号。没有可用登录或模型时明确报告哪步未验收。

## 安装验收

- 浏览器扩展加载成功，版本为根目录 `extension/manifest.json` 所示版本。
- `gemini-advisor/SKILL.md` 和 `scripts` 已安装。用该目录下的 `scripts/consult.py --show-level` 检查本机设置。`--set-level` 属于本机设置，不需要调用任何模型。
- 两条链路分别验收。网页文件工具要求确认改文件和跑检查；CLI 顾问只回传建议，由 Claude Code 按其原权限操作。

## 维护定位

- `extension/` 是浏览器扩展，`local_tools.py` 和 `Start-Agy-Mini.cmd` 是文件工具的服务。
- `claude-advisor/gemini-advisor/` 是技能源。`scripts/consult.py` 是入口，`advisor_bridge.py` 是一次性网页顾问服务，`delegation.py` 管理强度与委托说明。
- 安装和每日用法见 `README.md`。发布迁移包时请只放程序、文档和演示文件，不放运行日志、配对码、账号或项目私有文件。
