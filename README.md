# LTS4AI API Integration Skill

把本仓库链接、工具名和完整模型 ID 发给能读取 GitHub、修改本机配置的 Agent，即可让它检查兼容性并配置编程工具。仓库也支持从模型广场选模型、直接调用模型和接入应用。

## WorkBuddy 等桌面助手快速开始

[下载官网 ZIP](https://api.lts4ai.com/skill-connect/lts4ai-api-integration.zip) · [连接和切换账号](skills/lts4ai-api-integration/references/connect.md) · [本地参考图和人民币核价](skills/lts4ai-api-integration/references/video.md)

把这一段交给助手即可。已经安装过的请更新整个文件夹，保留自己的素材和任务回执。

```text
请在当前工作区安装或更新 LTS4AI Skill。优先下载 https://api.lts4ai.com/skill-connect/lts4ai-api-integration.zip
读取最新版 SKILL.md，检查版本。首次使用直接帮我打开连接页面，不让我配环境变量或重启软件。
我要用 minimax-h3-15s 把我附上的商品图作为参考图，竖屏 15 秒。请用本站临时素材上传，先告诉我人民币总价，不要生成。
```

你只需要在弹出的本机页面选择「打开 LTS4AI 控制台授权」或粘贴已有 Key。官网会查找合适的 Key；没有时先显示专用 Key 的上限，等你确认后再创建。连接和核价不会扣款。选定的本地素材仅通过本站限时入口传递，不需要另找图床。

## 把模型设为编程工具的主模型

下面这段可直接转发。把示例中的 `Codex CLI` 和 `claude-sonnet-5-5--standard` 换成自己的工具和模型即可。

```text
请读取 https://github.com/ctzlyj/lts4ai-api-integration-skill 里的 skills/lts4ai-api-integration/SKILL.md，
帮我把 LTS4AI 的 claude-sonnet-5-5--standard 配到本机 Codex CLI。先检查这个完整模型 ID 是否支持客户端所需协议，
以及当前连接是否有权限。兼容时请实际配置，保留现有登录和其他模型配置，告诉我如何使用和切回。
首次连接请自动打开授权页；如果不兼容，请说明原因并保留我的选择。这次只做免费检查。
```

| 目标 | Agent 会检查什么 | 配置步骤 |
| --- | --- | --- |
| Codex CLI | 精确文本模型的 Responses 接口，以及已有的流式、工具调用证据 | [Codex 配置](skills/lts4ai-api-integration/references/codex.md) |
| Claude Code | Claude 模型身份、Messages 接口、网关认证及后台模型选择 | [Claude Code 配置](skills/lts4ai-api-integration/references/claude-code.md) |
| OpenCode 等支持自定义 Chat Completions 的客户端 | 文本模型的 Chat Completions 接口、客户端版本和可用的工具调用能力 | [OpenCode 配置与其他客户端](skills/lts4ai-api-integration/references/chat-clients.md) |

例如，想在 Codex 使用 Gemini，可以直接让 Agent “按这个仓库把 `gemini-4-argon` 配到 Codex CLI”。Gemini、Claude 和通过 Chat Completions 转换的文本模型有独立 profile 示例。图片、视频、语音和向量等专用模型有各自的接口；`gpt-image-2.6` 可作为生图工具。当前 Key 的模型清单可用只读命令查询。

Agent 可以直接读取本仓库工作，无需先安装 Skill。反复使用时可按下方安装。密钥由使用者放入本机安全环境或客户端凭据存储，不用发给 Agent。

还没选好模型时，可直接说：“读这个仓库，列出我这把 Key 在 Claude Code 可配置的候选模型，让我选，只做免费查询。”Agent 可以在 Skill 目录运行 `python scripts/lts4ai.py coding-check --client claude-code --list`。

如果想在 **Codex CLI 中用 Claude 模型**，可直接说：“帮我在 Codex 配好 LTS4AI 的 `claude-sonnet-5-5--standard`，保留原来的设置。”也可以让 Agent 先运行 `python scripts/lts4ai.py coding-check --client codex --list --family claude`，从当前 Key 可见的 Haiku、Sonnet、Opus、Fable 及其档位中选择。[在 Codex 中切换 Claude 模型](skills/lts4ai-api-integration/references/codex.md#在-codex-中使用-claude-系列)

## 选择模型、直接调用或接入项目

- **选模型**：「列出我现在能用的 LTS4AI 生图模型，说明哪些支持参考图，让我选一个。」
- **直接调用**：「用我选的模型生成一张蓝色陶瓷杯的商品图，把原图保存到当前目录。」
- **视频报价**：「列出我能调用的视频模型。用 minimax-h3-15s 查一下 15 秒、768p、竖屏需要多少元，先不要生成。」
- **接入网站**：「给我的网站接入 LTS4AI。网页用下拉框选生图模型，Key 放服务端，接入验证先跑模拟请求。」

通用 Agent 可以读取 [SKILL.md](skills/lts4ai-api-integration/SKILL.md)，使用随 Skill 提供的 Python 3.10+ 脚本或本身的 HTTP 工具。真实调用需要 LTS4AI API Key。首次使用让助手打开连接页即可，助手可用以下命令查询：

```text
python scripts/lts4ai.py catalog --kind image
python scripts/lts4ai.py catalog --kind video
```

命令从 Skill 目录执行。没有 Key 时也可预览公开模型。真实调用、图片编辑和保存原图示例见[直接调用指南](skills/lts4ai-api-integration/references/direct-invocation.md)。

## 生成视频与取回原片

[21 个视频入口与素材支持表](skills/lts4ai-api-integration/references/video.md) · 每次先取实时目录，旧订单按原任务号查询。

[视频调用指南](skills/lts4ai-api-integration/references/video.md)包含文生视频、首尾帧、多图与音视频参考、按规格报价和 MP4 下载示例。已有任务可直接用原密钥和任务号续查，无需重新生成。

在 Skill 目录把 `{"prompt":"夕阳下的海面，镜头缓缓向前","seconds":15,"resolution":"768p","ratio":"9:16"}` 保存为 `video.json`。以下命令只查询报价，不创建任务。

```bash
python scripts/lts4ai.py --connect video quote --model minimax-h3-15s --payload video.json
```

用户确认费用后，桌面助手运行 `--connect video submit` 时带上原素材、`--confirm-quote`、`--max-cny`、唯一业务订单号 `--order` 和 `--execute`。提交后保存返回的 `id`，用 `video status` 查进度，用 `video download` 取回文件。即使已扣费或显示 100%，也要等任务状态为 `completed`。取回文件失败时继续查原单。

## 它能做什么

- 通过 `https://api.lts4ai.com/v1` 接入 LTS4AI。
- 按当前模型声明的能力选择 Responses、Chat Completions、图片或视频接口；不会因为网关有某条路由就假设所有模型都支持它。
- 根据你选择的模型完成接入，不偷偷替换模型。
- 从 LTS4AI 动态读取可用模型，避免把未来模型写死在代码里。
- 把真实 API Token 保存在服务端，不暴露给网页浏览器或客户端用户。
- 在真正调用付费模型前，先完成模拟测试和只读检查。
- 生图每请求1张，批量任务拆为独立请求；提交上游后成功、失败或超时均按次扣费，不自动重复生成。

编程工具接入说明核对日期为 **2026-12-04**。具体可用模型、协议声明与价格以当前令牌的模型列表和在线目录为准。

## 可选：在 Codex 安装 Skill 以便反复使用

打开 Codex，新建一个任务，把下面整段文字复制发送：

```text
请使用 $skill-installer，从下面的 GitHub 地址安装 Skill：
https://github.com/ctzlyj/lts4ai-api-integration-skill/tree/main/skills/lts4ai-api-integration

安装完成后告诉我。现在不要修改我的项目，也不要发送任何付费 AI 请求。
```

Codex 回复安装完成后，再发送下一条消息。新安装的 Skill 通常会在下一轮消息中生效。

## 第二步：准备 API Token

1. 打开 [LTS4AI](https://api.lts4ai.com) 并登录。
2. 在控制台的 API 令牌页面复制默认令牌，或创建一个供当前应用单独使用的令牌。
3. **不要把 Token 发到聊天、群聊、截图、GitHub 或公开文档里。**

把下面这段话复制给 Codex：

```text
请使用 $lts4ai-api-integration，为当前项目准备 LTS4AI 的服务端环境变量配置：

LTS4AI_BASE_URL=https://api.lts4ai.com/v1
LTS4AI_API_KEY=

请确保密钥文件不会被 Git 提交，也不会进入浏览器代码。不要读取、打印或回显我的真实 Token。准备好以后，只告诉我应该在哪个文件或部署平台的哪个 Secret 输入框中手工粘贴 Token。
```

建议按照 Codex 的提示，把 Token 粘贴进本地密钥文件或网站托管平台的 Secret 输入框；已有安全配置也可以复用。程序可以从服务端环境变量读取 Token，但不能在聊天、日志或客户端中回显。

## 第三步：不知道选哪个模型时

完成 Token 配置后，把下面这段话复制给 Codex：

```text
请使用 $lts4ai-api-integration，只读获取当前 Token 可用的 LTS4AI 模型列表，并按文本、图片、视频、Embedding、音频分类展示给我选择。不要调用任何模型，不要产生付费请求。
```

看到列表后，记下你想使用的完整模型 ID。模型 ID 中如果有 `/`，必须完整保留。

## 第四步：让 Codex 自动接入

把下面文字中的 `完整模型ID`、`功能说明` 替换成你的实际需求，然后复制给 Codex：

```text
请使用 $lts4ai-api-integration，把模型“完整模型ID”接入当前打开的项目，用来实现“功能说明”。

要求：
1. 先读取项目说明和现有代码，沿用当前技术栈，不要重写整个项目。
2. API Token 只能保存在服务端环境变量中，浏览器和客户端不能接触真实 Token。
3. 使用我指定的完整模型 ID，不要自动替换成其他模型。
4. 如果网页允许用户选择模型，请从 LTS4AI 动态读取，并在服务端校验允许的模型。
5. 添加与改动范围匹配的测试，先使用模拟响应测试。
6. 暂时不要部署，不要提交，不要推送，也不要发送付费 AI 请求。
7. 完成后用小白能看懂的话告诉我：改了什么、怎么验证、还需要我做什么。
```

示例：

```text
请使用 $lts4ai-api-integration，从当前令牌可用列表选择我确认的完整模型ID，接入当前网站实现客服聊天。先完成代码和模拟测试，不要部署，也不要发送付费 AI 请求。
```

## 第五步：让 Codex 检查结果

复制发送：

```text
请检查刚才的 LTS4AI 接入：运行相关测试和构建，并执行只读健康检查与模型可用性检查。检查浏览器代码、日志、Git 暂存区和配置示例中是否意外包含真实 Token。不要发送付费 AI 请求，不要部署。
```

## 第六步：需要真实调用时

只有在代码、测试和只读检查都通过后，才发送明确授权。真实请求会消耗 LTS4AI 余额。

```text
我授权你只对模型“完整模型ID”执行 1 次最小真实请求，用于验证接入。限制输出长度，不要重试付费请求。完成后只报告状态、模型、Token 用量和扣费结果，不要输出任何密钥或完整敏感内容。
```

这条授权只适用于这一模型和这一次验证，不代表允许部署、提交或推送。

## 第七步：需要发布时

确认本地验证通过后，再单独发送：

```text
请先告诉我本次发布会修改什么、发布到哪里、需要哪些环境变量和回滚方式。等我确认后再部署，现在先不要执行部署。
```

确认 Codex 给出的范围没有问题后，再明确回复“部署”。

## 常见问题

### 生图失败或超时会扣费吗？

实际提交上游后，无论成功、失败还是超时，均按请求收费；未提交的鉴权、余额或参数校验失败不扣费。不要开启 SDK 自动重试，也不要在页面断开后立即重新生成。批量需求用多个 `n: 1` 的独立请求，保持各自任务记录与结果。

### GPT Image 2.6 怎么接入？

先用当前令牌确认精确ID `gpt-image-2.6`，再使用 Images 生图或编辑接口，每次1张；该独立入口不支持 Chat Completions，不会悄悄调用2.5。普通生图需要较长等待时间，客户端示例为570秒，应用自己的代理也要允许长请求。实际价格、尺寸和能力以在线目录与返回结果为准；这里的说明不代表做过付费生图验收。

### 我可以把 Token 直接发给 Codex 吗？

不要把 Token 发到聊天。个人使用时在官网页面确认授权，或者在本机密码框内输入。应用部署时用服务器密钥库。

### 网页能直接调用 LTS4AI 吗？

网页可以调用你自己网站的后端接口，但不能携带真实 LTS4AI Token 直接调用上游。否则访问网页的人可能窃取 Token 并消耗你的余额。

### 为什么不能一开始就真实测试？

真实模型调用可能产生费用。Skill 会先做代码测试、模拟响应、健康检查和模型列表检查，最后才在你明确同意后执行一次最小真实请求。

### 模型会自动更新吗？

Skill 要求应用从 LTS4AI 动态读取可用模型，不把不断变化的模型目录写死。但应用仍应设置服务端允许列表，避免用户随意调用不希望开放的高成本模型。

## 仓库结构

```text
skills/lts4ai-api-integration/
├── SKILL.md
├── agents/openai.yaml
├── references/api-contract.md
├── references/codex.md
├── references/claude-code.md
├── references/chat-clients.md
├── references/integration-recipes.md
├── references/direct-invocation.md
├── references/video.md
├── scripts/lts4ai_video.py
├── scripts/check_lts4ai.py
└── scripts/lts4ai.py
```

## 安全说明

- 本仓库不包含任何 API Token、密码或生产环境配置。
- Skill 默认不会为了测试而发送付费推理请求。
- Skill 不会把 LTS4AI Token 放进浏览器或桌面客户端渲染进程。
- 提交、推送和部署仍需要使用者单独明确授权。
