# OpenCode 与自定义 Chat Completions 客户端

> 仅用于用户明确指定的独立编程客户端。WorkBuddy 直接调用时请用[本机连接](connect.md)，无需用户配置环境变量或重启。

先用当前环境的 Key 运行只读检查。这里以 `deepseek-v4.1-flash` 为例；收到其他 ID 时，在命令和配置中原样代入。

```text
python scripts/lts4ai.py coding-check --client chat-completions --model "deepseek-v4.1-flash"
```

只有文本模型声明 `/v1/chat/completions` 才走下面的配置。能否编辑代码还取决于客户端的编辑方式、模型的工具调用和流式行为；公开目录只能证明接口声明。启动工具的进程须能读取使用者自己的 `LTS4AI_API_KEY`。GUI 和后台服务可能需要单独配置环境或重新启动。

## OpenCode

先查 `opencode --version`。按用户指定范围合并到已有的 `opencode.json` 或 `opencode.jsonc`，保留其他提供方、模型和注释。项目配置在对应项目目录中；个人配置通常在 `~/.config/opencode/`。只需让模型出现在选择列表时，省略顶层 `model`。需要更改默认模型时，先记下旧值。同名提供方如果已指向其他服务，请选用新的本地名称。

**OpenCode 1.x** 使用 `provider` 和 `npm`。下列 `model` 值的第一个 `/` 前面是本地提供方名，后面是完整模型 ID；例如 ID 自带的 `vendor/` 前缀仍要保留。

```json
{
  "model": "lts4ai/deepseek-v4.1-flash",
  "provider": {
    "lts4ai": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "LTS4AI",
      "options": {
        "baseURL": "https://api.lts4ai.com/v1",
        "apiKey": "{env:LTS4AI_API_KEY}"
      },
      "models": {
        "deepseek-v4.1-flash": { "name": "deepseek-v4.1-flash" }
      }
    }
  }
}
```

**OpenCode 2.x** 使用 `providers` 和 `package`。`selected` 是本地选择名，`modelID` 是实际发给 LTS4AI 的完整 ID。添加多个模型时，每个模型使用独立的选择名。

```json
{
  "model": "lts4ai/selected",
  "providers": {
    "lts4ai": {
      "env": ["LTS4AI_API_KEY"],
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": { "baseURL": "https://api.lts4ai.com/v1" },
      "models": {
        "selected": { "modelID": "deepseek-v4.1-flash" }
      }
    }
  }
}
```

用 `opencode models` 核对本地选择名是否出现。此步骤只列模型。会话标题、子 Agent 等可能有独立的模型设置；如果用户要求所有请求都使用指定模型，还要检查这些设置。回退时恢复原 `model` 值并移除本次增加的条目。[1.x 提供方文档](https://opencode.ai/v1/docs/providers/#custom-provider) · [2.x 提供方文档](https://opencode.ai/docs/providers/#custom) · [版本迁移对照](https://opencode.ai/docs/migrate-v1/#providers)

2026-12-03 用 Windows 版 OpenCode 1.19.6、假 Key 和本地模拟网关验证了 1.x 示例。客户端正确列出模型，向 `/v1/chat/completions` 发送了完整模型 ID 并接收了流式文本。2.x 示例通过了官方配置结构校验。两项均未测试真实供应商推理。

## 其他客户端

核对所用版本的官方文档或本机设置，确认它支持自定义服务地址和上游模型 ID，并查明所用协议。对于支持 Chat Completions 的客户端，选择相应的 OpenAI-compatible 提供方，将 Base URL 设置为 `https://api.lts4ai.com/v1`，凭据来自使用者的本地安全存储，Model ID 填完整 ID。若设置栏要求完整请求地址，填 `https://api.lts4ai.com/v1/chat/completions`。插件如通过自己的云服务转发，需要先向使用者说明密钥和代码将经过哪里。

若工具只允许从自家模型列表中选择，说明客户端限制并提供同模型可用的接入方式。若工具要求原生工具调用且暂无对应证据，说明“配置已加载，工具往返待验证”。仅在用户要求实测及预算允许时发送真实请求。
