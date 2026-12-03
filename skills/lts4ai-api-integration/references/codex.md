# 将 LTS4AI 模型设为 Codex CLI 的编程主模型

Codex 的自定义 provider 使用 Responses。先从 Skill 目录运行 `python scripts/lts4ai.py coding-check --client codex --model "完整模型ID"`，核对同一把 Key 的可见性和该 ID 的 `POST /v1/responses` 支持情况。编程会话还需要流式输出和工具调用往返。只有目录证据时，向用户报告“协议匹配，工具调用待验证”。只有 Chat Completions 的模型可用于支持该协议的客户端。图片、嵌入等专用模型可作为相应任务的工具使用。保留用户选定的 ID 和用途，切换客户端或另行搭建适配器需取得用户同意。

## 使用独立的 CLI 配置

1. 在启动 Codex 的环境中设置 `LTS4AI_API_KEY`。配置文件只写变量名。若 Key 尚未就绪，可先准备配置，再提示用户在其终端或密钥管理器中设置。
2. 查看 `codex --version`。0.134.0 起，`codex --profile lts4ai` 从 `$CODEX_HOME/lts4ai.config.toml` 读取独立配置。默认位置是用户主目录下的 `.codex/lts4ai.config.toml`，Windows 同理。新建该文件时保留原有的 `config.toml`。若同名 profile 或 provider 已用于其他服务，另选未使用的名称，并同步修改命令和表名。旧版先核对其配置格式。项目里的 `.codex/config.toml` 会忽略 provider 定义。
3. 把下例中的 `EXACT_MODEL_ID` 换成完整 ID，保留大小写、前缀和分隔符。这里的 `base_url` 以 `/v1` 结尾，Codex 会追加 `/responses`。

```toml
model = "EXACT_MODEL_ID"
model_provider = "lts4ai"

[model_providers.lts4ai]
name = "LTS4AI"
base_url = "https://api.lts4ai.com/v1"
env_key = "LTS4AI_API_KEY"
wire_api = "responses"
```

如果用户明确要求修改默认设置，将所需字段合并到用户级 `config.toml`。先保存旧文件，顶层字段放在首个表之前，同名字段或表在原处更新，保留其他 provider、MCP 和登录设置。桌面端或 IDE 能否选择该 profile，需按实际客户端确认。

## Fable 专用配置

2026-12-03 的网关发布为七个 Fable 公开别名接入了 Responses。以 `claude-fable-5-2` 为例，以下是一份完整 profile，可直接替代上面的通用示例。若用户选的是已支持的其他 Fable 别名，只替换 `model` 的值。

```toml
model = "claude-fable-5-2"
model_provider = "lts4ai"
model_reasoning_effort = "none"
web_search = "disabled"

[model_providers.lts4ai]
name = "LTS4AI"
base_url = "https://api.lts4ai.com/v1"
env_key = "LTS4AI_API_KEY"
wire_api = "responses"

[model_providers.lts4ai.capabilities]
remote_compaction = "unsupported"
```

这组参数使用客户端本地工具、MCP 工具和本地上下文压缩。公网验收使用真实 Codex CLI、`claude-fable-5-2` 和隔离模拟上游，完成了工具调用与结果回传。该回执涵盖网关协议转换，本次验收的真实供应商请求数为零。其他模型的托管搜索、推理强度和压缩能力需按该模型另行核对。

## 检查、启动和恢复

- **免费检查**。使用目录命令核对模型。在支持上述 profile 的 CLI 上，可运行 `codex --profile lts4ai mcp list` 让客户端读取配置，无需发起模型请求。只需查看退出状态和配置错误，保留本机 MCP 列表的私密性。此检查无法确认上游是否可用。
- **开始使用**。从能读取 Key 的终端运行 `codex --profile lts4ai`，新建会话。核对选中的模型和 provider 后再发任务。若 CLI 加载了其他模型或代理，检查命令行覆盖项、项目模型选择以及本机代理接管情况。
- **真实验证**。发送提示词会按模型计费。若用户授权验证工具调用，可让它读取一个内容已知的无敏感信息的小文件并复述。一次工具往返可能包含多次推理，预算须覆盖整个验证。分别报告配置加载、实际选用的模型、工具回传以及可核实的费用。
- **恢复**。退出这次会话，按原先的命令启动即可恢复原选择。曾按用户要求修改默认配置时，还原本次改动的字段。若期间还有其他设置更新，保留这些更新。

配置格式、profile 加载顺序及自定义 provider 字段见 [Codex 高级配置](https://learn.chatgpt.com/docs/config-file/config-advanced#profiles) 与 [Codex 配置参考](https://learn.chatgpt.com/docs/config-file/config-reference)。
