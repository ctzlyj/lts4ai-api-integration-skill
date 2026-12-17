# 把 LTS4AI 模型设为 Claude Code CLI 主模型

> 仅用于用户明确指定的独立编程客户端。WorkBuddy 直接调用时请用[本机连接](connect.md)，无需用户配置环境变量或重启。

先确认用户选的是 Claude 文本模型，并且当前 Key 可见该完整 ID。在 Skill 目录运行 `python scripts/lts4ai.py coding-check --client claude-code --model "完整模型ID"`，检查该模型声明了 `anthropic`，对应 `POST /v1/messages`。缺少 Key 时只能确认公开目录。Anthropic 对第三方网关的官方支持范围限于 Claude 模型；其他模型即使声明 Messages 协议，也不能据此承诺官方 Claude Code 兼容。[官方网关说明](https://code.claude.com/docs/en/llm-gateway)

例如 `claude-fable-5-2` 在 2026-12-03 的公开目录中声明支持 Messages。当天用官方 Windows 版 Claude Code 2.1.335、假 Key 和本地模拟网关验收：CLI 向 `/v1/messages` 发出两次流式请求，均携带指定模型 ID 和 Bearer 认证；第一轮发起 `Read`，第二轮携带实际读到的随机标记并返回最终文本。该模拟验证了客户端行为，真实 LTS4AI 上游交付需另行验证。线路方的适配声明仅适用于其明确列出的线路。

## 在一个新终端中配置

在实际运行 CLI 的本机终端中准备 `LTS4AI_API_KEY`。先检查是否存在其他网关地址、`ANTHROPIC_API_KEY`、`CLAUDE_CODE_OAUTH_TOKEN`、`apiKeyHelper`、云提供商模式或受管设置，只检查来源与是否设置，不打印凭据。如果现有配置会覆盖目标地址或注入其他凭据，先选用独立配置或处理该冲突，避免把 Key 发到其他网关。保留用户已有登录。[环境变量优先级](https://code.claude.com/docs/en/env-vars)

将下列示例 ID 替换为用户确认的完整 ID。Claude Code 会自行追加 `/v1/messages`，因此使用站点根地址。以下命令只设置这个终端的变量，不启动会话。

**Windows PowerShell**

```powershell
if (-not $env:LTS4AI_API_KEY) { throw '请在本机配置 LTS4AI_API_KEY，然后重试' }
$env:ANTHROPIC_BASE_URL = 'https://api.lts4ai.com'
$env:ANTHROPIC_AUTH_TOKEN = $env:LTS4AI_API_KEY
$env:ANTHROPIC_MODEL = 'claude-fable-5-2'
```

**macOS 或 Linux 的 Bash、Zsh**

```sh
: "${LTS4AI_API_KEY:?请在本机配置 LTS4AI_API_KEY，然后重试}"
export ANTHROPIC_BASE_URL='https://api.lts4ai.com'
export ANTHROPIC_AUTH_TOKEN="$LTS4AI_API_KEY"
export ANTHROPIC_MODEL='claude-fable-5-2'
```

用户要开始实际使用时，从这个终端运行 `claude --model "完整模型ID"`，用实际 ID 替换引号中的文字。显式参数选择本次主模型。关闭专用终端即可撤销上述变量变更。[Claude Code 网关接入](https://code.claude.com/docs/en/llm-gateway-connect)

## 需要跨会话生效时

默认用户范围用 `~/.claude/settings.json`（Windows 为 `$HOME\.claude\settings.json`）。仅当前项目的个人设置用 `.claude/settings.local.json`，手工创建时确认已被 Git 忽略。若使用自定义配置目录或组织策略，以实际生效的路径和策略为准。先记录即将改动的字段和旧值，在现有 JSON 对象内合并下面两个字段，保留已有的其他 `env` 项、权限和插件设置。回退时仅还原这次改动，然后重启 CLI。[设置范围与合并优先级](https://code.claude.com/docs/en/settings)

```json
{
  "model": "claude-fable-5-2",
  "env": {
    "ANTHROPIC_BASE_URL": "https://api.lts4ai.com"
  }
}
```

将示例模型换为目标 ID。每次启动时，通过本机启动脚本或密钥管理器把 `LTS4AI_API_KEY` 注入进程的 `ANTHROPIC_AUTH_TOKEN`，使用上面相应 shell 的赋值语句。JSON 的 `env` 值按字面读取，写 `"${LTS4AI_API_KEY}"` 会把占位符本身发出去。终端启动的 CLI 和桌面启动的编辑器可能继承不同的环境。

**主模型与其他调用。** `--model` 选择主会话。后台小任务可能用 Haiku，子代理和技能也可显式指定其他模型。用户要求将后台任务也交给主模型时，说明费用影响，再把 `ANTHROPIC_DEFAULT_HAIKU_MODEL` 和 `CLAUDE_CODE_SUBAGENT_MODEL` 设为同一完整 ID，检查已有的显式覆盖。配置过的 `fallbackModel` 和部分模型内置的自动切换也可能换模。要求严格限定消费模型时，优先使用已限定该 ID 的用户 Key。无法确认限制实际生效时，报告为“仅配置主模型”。[模型、子代理与回退设置](https://code.claude.com/docs/en/model-config)

## 免费核对

1. 运行 `claude --version` 并复核上面的只读目录结果。在支持独立 `claude doctor` 子命令的版本可检查安装和设置文件，无需启动对话。在已有会话中可用 `/status` 看根地址、凭据来源，用 `/model` 看主模型，不提交提示词。[CLI 参考](https://code.claude.com/docs/en/cli-reference)
2. 把结果准确报告为“配置已写入”“当前 Key 可见”或“目录声明 Messages”。若需离线验证工具调用，用隔离的本地模拟 Messages 服务和假 Key 检查流式 `tool_use` 与下一轮 `tool_result`。真实使用或付费验收另按用户授权与预算执行；配置阶段不自动运行 `claude -p` 或发送探测消息。
