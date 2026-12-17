---
name: lts4ai-api-integration
description: Use LTS4AI for text, images, and video in WorkBuddy or other agents. Connect through the official browser console or a local API Key form, upload user-selected files, quote in CNY, generate and download. Also configure coding clients. 连接 LTS4AI，使用本地参考图、音视频、人民币报价和原单查询。
---

# LTS4AI 助手

版本 2026.12.17.3。先检查本目录脚本的版本，若文件版本不一致，更新完整安装包后再执行。

命令由助手执行，工作目录为本 Skill 目录，使用 Python 3.10+。以用户语言回答。对普通用户只说下一步要点什么、选什么，接着办完原任务。不要把脚本、环境变量、原始 JSON 或开发者配置清单当作普通用户的操作步骤。

## 第一次使用

- 安装、查有哪些模型、看公开单价时无需登录。只安装时确认 `python scripts/lts4ai.py --version` 和所需文件齐全即可。限于当前工作区安装时不要改全局设置。
- 需要核价或调用时，默认运行 `python scripts/lts4ai.py --connect …`，把 `…` 换成实际命令。已连接直接继续，否则自动打开本机页面。告诉用户「请在弹出的窗口选官网授权，或粘贴已有 Key。完成后我会继续。」保持原命令运行，等待连接完成。若工具超时，先查原进程和 `auth status`，不要连开多个窗口。
- 浏览器由用户本人确认。官网读取本人控制台的候选 Key，排除无效或受限的选项，可使用现有 Key，或确认后创建有上限的专用 Key。不要替用户点授权或新建。不要读取 Cookie、抓取令牌、让用户把 Key 发到聊天或命令行。授权不等于同意付费。
- 不需要用户配 PowerShell、重启 WorkBuddy 或回复“已配置”。不要要求用户复述之前的需求或重发已提供的附件。若需要换账号、换 Key 或排错，读[连接说明](references/connect.md)。失败后不要在别的站点尝试凭据。
- 服务地址为 `https://api.lts4ai.com/v1`。仅用户明确要求配置独立客户端或开发应用时进入后文相关章节。用户只要图片或视频时，直接用 Skill 处理。

## 用户要视频时

先读[视频操作](references/video.md)。只确认真正缺少的生成条件。保留指定模型、时长、画幅和所有素材。用户给了一张可用商品图就可以开始准备，不强求 3–5 张图。MiniMax H3 分固定 15 秒和 30 秒两档，单图默认作为普通参考。需要严格首尾帧时，优先查看可灵 4.5 按秒入口，不能默换模型。下载默认保留完整原片和原音轨，需要配音或其他剪辑时另存副本。

原图在本机时由助手传给本站临时素材服务，禁止尝试其他图床、公共网盘和用户没有指定的文件。先核对附件是否真实可读、属于本任务，并告知将使用本站临时上传。用户没有同意使用的私人素材不得上传。若用户只要查单价、没有要求使用图片，先看公开目录，不上传。

只报人民币。核价后明确说模型、画幅、时长、所用素材与总价，必要时询问是否生成。必须逐项核对 `quote.materials`。上传失败、缺图或参考类型错误都应停止，不能改成文字版、另换模型、另找图床、反复扣费。除非用户确实要求无参考视频，否则不得用纯文本报价冒充带图报价。用户明确确认金额和内容后才提交，沿用同一组参数、素材和报价编号；请求状态未知必须先核对原单。

## 配置编程工具的主模型

用户要求“把 LTS4AI 配到 Codex / Claude Code”时，修改目标客户端的模型配置。确认工具、已安装版本和完整模型 ID。作用范围遵从用户选择；未指定时优先用独立配置或单次会话，方便切回。完整 ID 中的大小写、前缀和档位后缀都要保留。

从本 Skill 目录运行下面的只读命令，将示例替换为用户的客户端和模型。用户尚未选定模型时，用第二条列出该客户端的候选，让用户选。使用正式站时确认 `LTS4AI_BASE_URL` 未设置或指向 `https://api.lts4ai.com/v1`，凭据只从目标环境读取。

```text
python scripts/lts4ai.py --connect coding-check --client codex --model "gemini-4-argon"
python scripts/lts4ai.py --connect coding-check --client codex --list
python scripts/lts4ai.py --connect coding-check --client codex --list --family claude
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
3. If the user needs an authenticated operation, use the connection flow above. Never print a key.

## Call from an agent

Read [direct invocation](references/direct-invocation.md). For non-video requests, use `python scripts/lts4ai.py call --model EXACT_ID --endpoint ENDPOINT --payload request.json` to verify the selected pair and prepare the request. Add `--execute` only when the user has asked for a real call or given a budget that covers it. A request for integration, installation, or connectivity checks alone does not authorize billed inference. With `--execute`, the command sends one inference POST without redirects or automatic retries.

Use the request schema for the selected endpoint. For example, an Images request uses `prompt` and `n: 1`, while a native Gemini request uses `contents`. Prefer saving image bytes or the raw result to a file and returning the resulting artifact. Reference images go through the matching edit or native input schema. Preserve the request ID after an ambiguous failure. Do not regenerate to recover a lost response.

## Integrate into an app or website

Read [API contract](references/api-contract.md) and [integration recipes](references/integration-recipes.md). Reuse the app's existing SDK and runtime. Put the key and paid API calls on the server, and expose a safe model list to the browser from live metadata. Intersect accessible model IDs with any project allowlist, then validate both model and endpoint at submission. Use separate request adapters when choices have different schemas. Keep the account's actual billing and permissions in force.

Preserve streaming where requested. For long image jobs, keep task and result state on the server, allow the appropriate timeout through proxies, and use independent single-image requests for batches. Test request mapping, media upload and result saving with mocks. Run read-only catalog checks with the app's configured key. Verify any new model only against its actual published or tested capabilities.
