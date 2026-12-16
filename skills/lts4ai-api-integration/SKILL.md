---
name: lts4ai-api-integration
description: Configure a selected LTS4AI model in Codex CLI, Claude Code, OpenCode, or another coding client after checking exact model, protocol and key access. Also discover and call Model Square models or integrate text, images, asynchronous video generation, video quotes, job status, MP4 downloads and streaming into applications.
---

# LTS4AI models

Use the production base URL `https://api.lts4ai.com/v1` and an LTS4AI API Key in the runtime's `LTS4AI_API_KEY` secret. The commands below are relative to this Skill directory. Python 3.10 or later is sufficient. Use your agent's HTTP tool or runtime and the same API contract if Python is unavailable.

## 配置编程工具的主模型

用户要求“把 LTS4AI 配到 Codex / Claude Code”时，修改目标客户端的模型配置。确认工具、已安装版本和完整模型 ID。作用范围遵从用户选择；未指定时优先用独立配置或单次会话，方便切回。完整 ID 中的大小写、前缀和档位后缀都要保留。

从本 Skill 目录运行下面的只读命令，将示例替换为用户的客户端和模型。用户尚未选定模型时，用第二条列出该客户端的候选，让用户选。使用正式站时确认 `LTS4AI_BASE_URL` 未设置或指向 `https://api.lts4ai.com/v1`，凭据只从目标环境读取。

```text
python scripts/lts4ai.py coding-check --client codex --model "gemini-4-argon"
python scripts/lts4ai.py coding-check --client codex --list
python scripts/lts4ai.py coding-check --client codex --list --family claude
```

单模型结果中的 `candidate` 表示该 Key 可见且目录协议匹配。`public_preview` 仅供无 Key 预览或准备配置。两者的退出码都是 0，必须读取 JSON 的 `status`。`historical_only` 表示只有旧验收证据，其余未通过状态按字段说明报告，保留当前工作配置。目录查询失败或认证被拒时，先解决对应错误。协议声明、配置成功加载、真实供应商完成工具往返是三种不同的结果。

| 目标 | `--client` | 客户端条件 | 配置指南 |
| --- | --- | --- | --- |
| Codex CLI（包括在 Codex 中使用 Claude 系列） | `codex` | Responses | [配置、切换模型与工具调用](references/codex.md) |
| Claude Code | `claude-code` | Claude 模型和 Anthropic Messages | [网关认证与主模型选择](references/claude-code.md) |
| OpenCode 或其他 OpenAI-compatible 聊天客户端 | `chat-completions` | Chat Completions | [OpenCode 与自定义客户端](references/chat-clients.md) |

打开对应指南，按用户请求实际写入配置，保留其他提供方、登录和用户已有改动。密钥留在本机环境或凭据存储里，不进入聊天、命令参数或版本库。如果组合不兼容，指出缺的是哪项能力，给出能使用**同一模型**的客户端或专用接口。生图、视频、音频和向量模型可通过各自的 API 作为辅助工具。换模型或换工具由用户决定。只有只读权限的 Agent 应给出可直接应用的配置，并说明尚待写入。

用配置解析器或客户端的只读命令核对配置，交付时说明生效范围、启用方式、如何切回以及已验证到哪一步。发送提示词和自动工具循环可能产生多次计费，真实测试按用户当次授权与预算执行。

## Choose a model

1. Run `python scripts/lts4ai.py catalog --kind image` for image choices, `--kind text` for text, `--kind video` for video, or omit the filter for all models. The command combines the Model Square's `GET /api/pricing` and the key's authenticated `GET /v1/models`. With no key it previews the public catalog and reports access as unverified. A model granted to the key but missing compatible endpoint data stays listed. Resolve its API contract before calling it.
2. If the user supplied an ID, validate it with `catalog --model EXACT_ID` and retain it exactly, including prefixes. Otherwise offer relevant accessible choices. For images, distinguish generation, editing, reference-image support, and the exact endpoint. Show size and price only if verified. Do not silently switch models or default to an expensive model.
3. If a key is missing, continue public discovery or project setup and tell the user where to configure the secret. They can sign in to LTS4AI and open API Tokens to copy their initial token or create an app-specific token. Never ask them to paste a key into chat, put it in a URL, or expose it to browser code.

## 生成视频、查单和下载

视频请求先读[视频调用指南](references/video.md)。用 `catalog --kind video` 确认 `openai-video` 入口和精确 ID。按秒与按次入口分别核对。通过 `GET /v1/videos/catalog` 查看各档时长、画质、首尾帧及多素材参考限制。按次同价时优先遵从用户指定时长；追求最长素材时比较同档最长时长的报价。使用 `video quote --model EXACT_ID --payload video.json` 获取所选规格的积分，不能用列表默认价推算。仅报价不创建任务。

有真实生成授权时，使用 `video submit`、原始参数、唯一的 `--order` 和 `--execute`。按适用的预算设置 `--max-points`。保存 `id`，使用原密钥运行 `video status --task ID` 和 `video download --task ID --wait 1200 --output result.mp4`。已扣费或进度 100% 都可能仍在取回文件。等到 `completed` 再下载，超时、响应丢失或下载失败时保留原单，禁止换号重发。

## Call from an agent

Read [direct invocation](references/direct-invocation.md). For non-video requests, use `python scripts/lts4ai.py call --model EXACT_ID --endpoint ENDPOINT --payload request.json` to verify the selected pair and prepare the request. Add `--execute` only when the user has asked for a real call or given a budget that covers it. A request for integration, installation, or connectivity checks alone does not authorize billed inference. With `--execute`, the command sends one inference POST without redirects or automatic retries.

Use the request schema for the selected endpoint. For example, an Images request uses `prompt` and `n: 1`, while a native Gemini request uses `contents`. Prefer saving image bytes or the raw result to a file and returning the resulting artifact. Reference images go through the matching edit or native input schema. Preserve the request ID after an ambiguous failure. Do not regenerate to recover a lost response.

## Integrate into an app or website

Read [API contract](references/api-contract.md) and [integration recipes](references/integration-recipes.md). Reuse the app's existing SDK and runtime. Put the key and paid API calls on the server, and expose a safe model list to the browser from live metadata. Intersect accessible model IDs with any project allowlist, then validate both model and endpoint at submission. Use separate request adapters when choices have different schemas. Keep the account's actual billing and permissions in force.

Preserve streaming where requested. For long image jobs, keep task and result state on the server, allow the appropriate timeout through proxies, and use independent single-image requests for batches. Test request mapping, media upload and result saving with mocks. Run read-only catalog checks with the app's configured key. Verify any new model only against its actual published or tested capabilities.
