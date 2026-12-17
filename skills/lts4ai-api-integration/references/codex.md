# 将 LTS4AI 模型设为 Codex CLI 的编程主模型

> 仅用于用户明确指定的独立编程客户端。WorkBuddy 直接调用时请用[本机连接](connect.md)，无需用户配置环境变量或重启。

Codex 的自定义 provider 使用 Responses。先从 Skill 目录运行 `python scripts/lts4ai.py coding-check --client codex --model "完整模型ID"`，核对同一把 Key 的可见性和该 ID 的 `POST /v1/responses` 支持情况。编程会话还需要流式输出和工具调用往返。只有目录证据时，向用户报告“协议匹配，工具调用待验证”。只有 Chat Completions 的模型可用于支持该协议的客户端。图片、嵌入等专用模型可作为相应任务的工具使用。保留用户选定的 ID 和用途，切换客户端或另行搭建适配器需取得用户同意。

## 使用独立的 CLI 配置

1. 在启动 Codex 的环境中设置 `LTS4AI_API_KEY`。配置文件只写变量名。若 Key 尚未就绪，可先准备配置，再提示用户在其终端或密钥管理器中设置。
2. 查看 `codex --version`。0.134.0 起，`codex --profile lts4ai` 从 `$CODEX_HOME/lts4ai.config.toml` 读取独立配置。默认位置是用户主目录下的 `.codex/lts4ai.config.toml`，Windows 同理。新建该文件时保留原有的 `config.toml`。若同名 profile 或 provider 已用于其他服务，另选未使用的名称，并同步修改命令和表名。旧版先核对其配置格式。项目里的 `.codex/config.toml` 会忽略 provider 定义。
3. 使用下面的配置。把 `model` 换成用户从当前 Key 目录选择的完整 ID，保留前缀、档位后缀和大小写。`base_url` 以 `/v1` 结尾，Codex 会追加 `/responses`。

## Gemini 和其他文本模型的起始配置

例如，选择 `gemini-4-argon` 时，把以下内容写入上述独立 profile。其他 Gemini 文本 ID 有 `gemini-4-carbon`、`gemini-4-hydrogen`、`gemini-4-neon` 和 `gemini-3.8-flash`。同一份 profile 也可用于目录支持的 Claude、GPT、DeepSeek 等文本模型；每次只改 `model`。Codex 统一发送 Responses 请求，公网网关根据选定的线路处理上游协议。

```toml
model = "gemini-4-argon"
model_provider = "lts4ai"
model_reasoning_effort = "none"
web_search = "disabled"

[model_providers.lts4ai]
name = "LTS4AI"
base_url = "https://api.lts4ai.com/v1"
env_key = "LTS4AI_API_KEY"
wire_api = "responses"
stream_idle_timeout_ms = 600000
stream_max_retries = 0
request_max_retries = 0

[model_providers.lts4ai.capabilities]
remote_compaction = "unsupported"
```

这组参数使用客户端本地工具、MCP 工具和本地上下文压缩，关闭托管搜索。流式等待上限留出 10 分钟，两项重试设置避免验收期间因超时重复提交。需要工具时请保留完整会话历史，包括网关返回的原始 `call_id`。对 Gemini，网关通过这个值保存下一轮需要的原生调用标识和思考签名；Codex CLI 会自动原样回传。若用户选择 `claude-fable-5-2`，同一份配置只需换模型名。若以后要启用供应商托管搜索、改变推理强度或启用远端压缩，按模型和线路分别核对支持情况。

若用户明确要求设为默认，把同样的字段合并到用户级 `config.toml`。先保存旧值，顶层字段位于首个表之前；已有的提供方和键在原处更新，保留其他设置及登录。桌面端或 IDE 能否选择该 profile，按实际客户端确认。

## 在 Codex 中使用 Claude 系列

从 Skill 目录列出当前 Key 可在 Codex 配置的 Claude 型号。完整 ID 可以包含日期、`--max` 或 `--standard`，切换时原样保留。

```text
python scripts/lts4ai.py coding-check --client codex --list --family claude
```

首次配置时，可将[现成的 Claude profile](../assets/lts4ai-claude.config.toml) 复制到用户 Codex 配置目录，保留文件名 `lts4ai-claude.config.toml`。若文件已存在，仅合并需要的设置。它从本机环境读取 `LTS4AI_API_KEY`，示例型号为 `claude-sonnet-5-5--standard`。用户指定其他型号时改用其完整 ID。在一次会话中换成 Opus 可用下面的命令；已有上节 `lts4ai` profile 的用户也可以直接用那个 profile 名称。

```text
codex --profile lts4ai-claude --model claude-opus-5-5--standard
```

Codex 仍使用 `wire_api = "responses"`，香港网关将请求转到该型号对应的 Claude Messages 线路，并把工具结果转回 Codex。保留 `web_search = "disabled"`、`model_reasoning_effort = "none"` 和本地压缩设置。工具命名空间、调用 ID 和工具结果均随会话历史传递。核对缓存读取量时使用 Responses 标准字段 `usage.input_tokens_details.cached_tokens`。当前 Claude 桥接不会根据 `prompt_cache_key` 自动生成 Anthropic 的 `cache_control`；模型能调用工具，也可能返回零缓存读取。

2026-12-04 的公开目录中有 39 个 Claude 入口（Haiku 4、Sonnet 11、Opus 17、Fable 7）。使用真实 Codex CLI、已发布的网关代码和本地模拟 Claude 上游，39 个入口都完成了两轮工具调用并返回了工具读取的随机值。该项验收覆盖客户端和网关转换。账号可见性以当前 Key 的目录为准，供应商实时交付需另行核实。

当日 09:10 的供应商只读目录核验覆盖全部现用线路。21 个带 `--max` 或 `--standard` 档位的公开别名，以及 `claude-haiku-5-5`，均在各自线路确认了精确模型可见。另 17 个无档位后缀的别名所在的线路，供应商于 09:12 返回 403，提示凭据无权访问该分组；同一线路近期的真实 Chat 调用也有 403。选择这些别名时请说明供应状态和核验时间，保留用户选定的型号与档位。检查结果的 `last_supplier_check` 为带日期的运营核验记录，供应商恢复后以新证据为准。

## 检查、启动和恢复

2026-12-04 的香港公网验收使用真实 Codex CLI。Argon、Hydrogen 和 3.8 Flash 均通过真实供应商的两轮测试，模型调用了本地 MCP 工具，收到工具结果并返回随机标记。Hydrogen 接续了原首轮流，Flash 的最终回答附带说明，其原包通过了客户端重放。Carbon 的真实线路返回 429，Neon 的同一请求在供应商记录中先限流后超时。这两款通过了模拟上游的工具往返测试，真实供应能力仍需复核。遇到此情况，请保留用户指定的 ID，并说明供应商状态。

- **免费检查**。使用目录命令核对模型。在支持上述 profile 的 CLI 上，可运行 `codex --profile lts4ai mcp list` 让客户端读取配置，无需发起模型请求。只需查看退出状态和配置错误，保留本机 MCP 列表的私密性。此检查无法确认上游是否可用。
- **开始使用**。从能读取 Key 的终端运行 `codex --profile lts4ai`，新建会话。核对选中的模型和 provider 后再发任务。若 CLI 加载了其他模型或代理，检查命令行覆盖项、项目模型选择以及本机代理接管情况。
- **真实验证**。发送提示词会按模型计费。若用户授权验证工具调用，可让它读取一个内容已知的无敏感信息的小文件并复述。一次工具往返可能包含多次推理，预算须覆盖整个验证。分别报告配置加载、实际选用的模型、工具回传以及可核实的费用。
- **恢复**。退出这次会话，按原先的命令启动即可恢复原选择。曾按用户要求修改默认配置时，还原本次改动的字段。若期间还有其他设置更新，保留这些更新。

配置格式、profile 加载顺序及自定义 provider 字段见 [Codex 高级配置](https://learn.chatgpt.com/docs/config-file/config-advanced#profiles) 与 [Codex 配置参考](https://learn.chatgpt.com/docs/config-file/config-reference)。
