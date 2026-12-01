# 咨询方法

用 Python 3.10+ 执行当前技能目录的 `scripts/consult.py`。用 UTF-8 临时文件传问题，每次只发一条。执行工具返回会话 ID 时等待原进程。

```powershell
# 按实际安装位置填写脚本绝对路径（如 $HOME/.codex/skills/gemini-advisor/scripts/consult.py）。
$advisorScript = Join-Path $HOME '.codex/skills/gemini-advisor/scripts/consult.py'
$advisorInput = New-TemporaryFile
try {
    [IO.File]::WriteAllText($advisorInput.FullName, @'
【用户原话】
（逐字粘贴用户原话，严禁总结、改写、补充思路或提供备选方案）

【客观事实与环境】
（仅列客观事实：当前路径、文件原文/片段、已执行动作、命令原始输出与退出码、工具/权限限制；不写主观判断与总结）
'@, [Text.UTF8Encoding]::new($false))
    python -B $advisorScript --mode agy --phase route --prompt-file $advisorInput.FullName
    $advisorStatus = $LASTEXITCODE
} finally {
    Remove-Item -LiteralPath $advisorInput.FullName
}
if ($advisorStatus -ne 0) { exit $advisorStatus }
```

- 续接时把 `--phase route` 换成 `--phase decision --chat '/app/实际句柄'` 或 `--phase review --chat '/app/实际句柄'`。只用脚本 stdout 末尾 `[[AGY_CHAT]]` 给出的路径，也可能是 `/u/0/app/…`。缺少句柄时，在下一轮补足相关前情。
- `--level 1` 独立诊断（针对卡点/选型直传原话与客观现场，去诱导、由 Gemini 独立定根因与方案），`--level 2` 顾问定纲（Gemini 独立定方案骨架、边界与硬性验收条件，Codex 落实局部细节并回传客观事实），`--level 3` 顾问主导（默认：Gemini 全程理解意图、派发指令并撰写全部用户屏幕文案，Codex 仅做纯客观执行与事实汇报）。显式档位优先于 `AGY_ADVISOR_LEVEL` 和本机设置。用 `--show-level` 查询。仅按用户请求用 `--set-level 1|2|3` 持久保存。档位设置与 Claude Code 版分开。
- 默认 Edge，装在 Chrome 时在调用进程设 `$env:AGY_ADVISOR_BROWSER = 'chrome'`。多账号可用 `AGY_ADVISOR_ACCOUNT` 指定 Gemini 地址中 `/u/` 后的数字。确保对应浏览器配置已登录且 Agy Mini 扩展已启用。扩展未接收请求时检查安装、浏览器配置及版本。首次配置时从仓库根目录的 `extension/` 加载解压缩扩展。顾问模式无需开启侧边栏的文件工具。
- 网页桥使用回环端口 8766，端口忙时等待前一个请求。默认 240 秒超时，可用 `--wait-seconds` 指定 60–480 秒。按需用 `--image <路径>`（可重复）。
- 用户明确要求时可改用 `--mode web`（手动转交）或 `--mode api`（需已有 `AGY_GEMINI_API_KEY` 和 `AGY_GEMINI_MODEL`，可能产生费用）。两种模式都需要另附相关前情，脚本不支持 `--chat`。

## 网页模型核验

常规会诊**优先通过上方的 `scripts/consult.py --mode agy` 走 Agy Mini 插件收发**，不要用浏览器操作工具代替 Agy Mini 发消息或接管后续轮次。现有 Agy Mini 顾问桥只回传正文与对话句柄，需要核验模型时，可用浏览器工具查看同一账号、同一对话的模型菜单与对应回复（脚本成功、Gemini 自报型号及正文措辞均不足以判断模型）：

1. **发送与核验**：先经 Agy Mini 插件发出并收回回复（后续轮次用 `--chat` 续接）。收到回复后，查该回复专属的模型标注与回退提示；若网页没有单独标注，需确认该对话当前仍显示 `Neon`（Gemini 4 Neon）或更强模型（如 `Carbon`），且该轮周围无回退提示，才可使用正文。若弹出“Pro 目前处于用量高峰”“此回答使用了其他模型”等提示，这条提示优先于输入框模型显示。看不到对应消息或无法核验时，按未核验处理。
2. **不合格即暂停并请求用户干预**：一旦发现实际模型低于 4 Neon 门槛、出现回退降级提示或无法核验，**立即搁置该条回复并暂停当前任务**，向用户如实回报看到的模型/提示并**请求用户干预**（例如请用户在网页手动切回 4 Neon 后重发，或指示下一步处理方式）。不要为了核验或重试自动改用付费 API。

用户明确要求 API 路径时，同样先确认配置指向合格模型，并以该次 API 响应的模型元数据核验；当前脚本正文输出本身不提供该证据。无法核验时同样暂停并请求用户干预。

参考 [Gemini 网页模型菜单](https://support.google.com/gemini/answer/18648722) 和 [Google 对 4 Neon 的说明](https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-neon/)。
