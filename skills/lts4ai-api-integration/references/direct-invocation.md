# Call LTS4AI from an agent

由助手执行命令。首次使用看[本机连接](connect.md)。有权调用的实际任务可用 `python scripts/lts4ai.py --connect call …`，连接完成后继续。不要让普通用户配置环境变量、手动上传图床或复制脚本。视频本地图片用[视频附件参数](video.md)，图片编辑用 `--file image=本地路径`。独立服务端接入时再参考应用部署指南。

```text
python scripts/lts4ai.py catalog --kind image
python scripts/lts4ai.py catalog --model gpt-image-2.6
python scripts/lts4ai.py call --model gpt-image-2.6 --endpoint image-generation --payload request.json
```

The catalog contains exact IDs, access, capabilities, endpoint names and live pricing fields. `available: null` means no key was supplied. When a key can see a model but its endpoint metadata is missing, consult that model's API documentation and apply the HTTP contract directly. A generic Chat endpoint does not make a text model an image model, and an image model's Chat support must be confirmed separately.

## 异步视频

`catalog --kind video` 列出视频入口。使用[视频调用指南](video.md)中的 `video quote`、`video submit`、`video status` 和 `video download`。使用 `call --endpoint openai-video` 时也会先查询报价，桌面模式提交还需要 `--execute --order ORDER_ID --confirm-quote QUOTE_ID --max-cny 金额`。视频的 `--output` 在提交时保存任务回执，在下载时保存 MP4。

## Pick the endpoint and payload

| Endpoint flag | Minimal JSON example | Response |
| --- | --- | --- |
| `openai-response` | `{"input":"Summarize this text"}` | Responses output, or SSE with `"stream":true` |
| `openai` | `{"messages":[{"role":"user","content":"Summarize this text"}]}` | Chat choices, or SSE |
| `anthropic` | `{"max_tokens":256,"messages":[{"role":"user","content":"Hello"}]}` | Messages content, or SSE |
| `gemini` | `{"contents":[{"parts":[{"text":"Hello"}]}]}` | Native Gemini candidates |
| `image-generation` | `{"prompt":"A blue ceramic mug","size":"1024x1024","n":1,"response_format":"b64_json"}` | Image data, inline Base64 or URLs |
| `image-edit` | `{"prompt":"Make the mug blue","n":1}` with `--file image=reference.png` | Image data |
| `openai-video` | `{"prompt":"A glass cup in warm light","seconds":5}` | Async task ID. See [video](video.md). |
| `embeddings` | `{"input":"Search text"}` | Embedding vectors |
| `speech` | `{"input":"Hello","voice":"alloy"}` with `--output speech.mp3` | Audio bytes |
| `transcription` or `translation` | `{}` with `--file file=clip.wav` | Transcript |

Use only the routes available for the selected model. Voices, sizes, output modalities, and request fields are model dependent. The command inserts the exact `model` into JSON or multipart form data. For Gemini it goes in the request path instead. Native Gemini reference images use `inlineData` with `mimeType` and Base64 `data` inside a `contents[].parts[]` element. When the image model requires it, set `generationConfig.responseModalities` to include `"IMAGE"`.

For non-video calls, select the exact ID and add `--execute`. For example, after the user has selected an image model and asked to generate:

```text
python scripts/lts4ai.py call --model gpt-image-2.6 --endpoint image-generation --payload request.json --save-image result.png --execute
python scripts/lts4ai.py call --model gpt-image-2.6 --endpoint image-edit --payload edit.json --file image=reference.png --save-image edit.png --execute
```

For the non-video endpoints above, `--output` saves the original response. `--save-image` decodes the first inline image in supported Images, Gemini, or Chat response formats without converting it. Choose the extension to match the returned bytes. If an upstream returns a temporary URL, use its original response and retrieve it without the LTS4AI bearer token. The helper does not follow media URLs.

Pass `--payload -` to read JSON from stdin. Text defaults to a 120-second socket timeout and image requests to 570 seconds. Use `--timeout` when the selected model and runtime require different limits. If a request fails after submission, keep the request ID or existing job receipt and check that request before considering another charge.

## HTTP tools instead of Python

Send the same GET discovery requests and intersect the Model Square entries with the key's model IDs. Use the exact endpoint path and payload schema above with `Authorization: Bearer <secret>` over HTTPS. Keep the secret out of tool output and disable redirects and automatic inference retries. Before any billable call, verify the user asked for the invocation and the selected model.
