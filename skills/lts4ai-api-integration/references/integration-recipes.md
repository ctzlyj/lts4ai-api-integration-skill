# Integration Recipes

Use the target repository's package manager, framework conventions, and error format. These examples contain placeholders only.

## TypeScript / Node.js

Install the official OpenAI SDK only if the project does not already have an OpenAI-compatible client:

```bash
npm install openai
```

Create one server-only client:

```ts
import OpenAI from 'openai'

function requiredEnv(name: string): string {
  const value = process.env[name]
  if (!value) throw new Error(`${name} is not configured`)
  return value
}

export const lts4ai = new OpenAI({
  apiKey: requiredEnv('LTS4AI_API_KEY'),
  baseURL: (process.env.LTS4AI_BASE_URL ?? 'https://api.lts4ai.com/v1').replace(/\/+$/, ''),
  timeout: 30_000,
  maxRetries: 0,
})
```

Validate an exact selected model:

```ts
export async function requireLts4aiModel(model: string): Promise<string> {
  const page = await lts4ai.models.list()
  const available = new Set(page.data.map((item) => item.id))
  if (!available.has(model)) throw new Error(`LTS4AI model is unavailable: ${model}`)
  return model
}
```

Responses API:

```ts
const model = await requireLts4aiModel(selectedModel)
const response = await lts4ai.responses.create({ model, input: userInput })
console.log(response.output_text)
```

Chat Completions compatibility:

```ts
const completion = await lts4ai.chat.completions.create({
  model: selectedModel,
  messages: [{ role: 'user', content: userInput }],
})
const text = completion.choices[0]?.message?.content ?? ''
```

Streaming Responses:

```ts
const stream = await lts4ai.responses.create({
  model: selectedModel,
  input: userInput,
  stream: true,
})

for await (const event of stream) {
  if (event.type === 'response.output_text.delta') process.stdout.write(event.delta)
}
```

## Website Backend Boundary

Never instantiate the client above in a browser component. A server route must authenticate the application user, validate request size, validate the selected model against a server-owned allowlist, call LTS4AI with the server-side key, and return sanitized JSON or an SSE stream.

A model picker uses a read-only server endpoint that joins `/api/pricing` and the server key's `/v1/models`, filters by application allowlist and emits entries such as `{ id, label, capabilities, endpoints }`. Use the exact ID as the option value and select an endpoint compatible with its task. List and generate routes must apply the same allowlist and key scope. For multi-tenant apps, cache separately by credential or validated tenant. Keep prompts and reference files out of the catalog request.

For text and image sharing a selector, dispatch server-side to a short map of request adapters. Chat uses `messages`, Responses uses `input`, Images uses `prompt`, and the native Gemini endpoint uses `contents`. Treat capability declarations as display plus request validation, not a reason to forward arbitrary paths from the browser. See [direct invocation](direct-invocation.md) for example payloads.

Minimal Next.js route shape for a Responses-only product allowlist:

```ts
import { lts4ai } from '@/server/lts4ai'

const allowedModels = new Set(
  (process.env.LTS4AI_ALLOWED_MODELS ?? '')
    .split(',')
    .map((value) => value.trim())
    .filter(Boolean),
)

export async function POST(request: Request) {
  const body = await request.json()
  if (typeof body.model !== 'string' || !allowedModels.has(body.model)) {
    return Response.json({ error: 'Unsupported model' }, { status: 400 })
  }
  if (typeof body.input !== 'string' || body.input.length === 0 || body.input.length > 20_000) {
    return Response.json({ error: 'Invalid input' }, { status: 400 })
  }

  try {
    const response = await lts4ai.responses.create({ model: body.model, input: body.input })
    return Response.json({ text: response.output_text })
  } catch {
    return Response.json({ error: 'AI request failed' }, { status: 502 })
  }
}
```

Add the framework's normal authentication, rate limiting, CSRF protection, timeout/cancellation, observability, and streaming primitives rather than inventing parallel infrastructure.

## Python

```python
import os
from openai import OpenAI

api_key = os.environ.get("LTS4AI_API_KEY")
if not api_key:
    raise RuntimeError("LTS4AI_API_KEY is not configured")

client = OpenAI(
    api_key=api_key,
    base_url=os.environ.get("LTS4AI_BASE_URL", "https://api.lts4ai.com/v1").rstrip("/"),
    timeout=30.0,
    max_retries=0,
)

response = client.responses.create(model=selected_model, input=user_input)
print(response.output_text)
```

## Raw HTTP / cURL

List models without exposing the key in source:

```bash
curl --fail-with-body \
  -H "Authorization: Bearer $LTS4AI_API_KEY" \
  https://api.lts4ai.com/v1/models
```

Responses request:

```bash
curl --fail-with-body \
  -H "Authorization: Bearer $LTS4AI_API_KEY" \
  -H "Content-Type: application/json" \
  https://api.lts4ai.com/v1/responses \
  -d '{"model":"MODEL_ID_FROM_V1_MODELS","input":"Hello"}'
```

Do not paste a real token into documentation, shell history, screenshots, issue reports, or chat. Prefer the environment-variable form even for local testing.

## Image Generation

After confirming that the exact selected model supports Images API generation, use a separate timeout and disable paid POST retries:

```ts
const imageClient = lts4ai.withOptions({ timeout: 570_000, maxRetries: 0 })
const image = await imageClient.images.generate({
  model: selectedModel,
  prompt,
  size: '1024x1024',
  n: 1,
  response_format: 'b64_json',
})
```

Treat returned URLs as temporary unless the contract explicitly says otherwise. Persist results server-side according to the application's storage policy; never log temporary signed URLs.

For GPT Image2.6, use the exact ID `gpt-image-2.6` after discovery; do not route it through Chat Completions or rename it2.5. For image edits, send the original reference file bytes as multipart `image` with `n: 1`. A batch consists of independent requests, not `n > 1`.

Python image calls can override the text client's timeout without enabling retries:

```python
image = client.with_options(timeout=570.0, max_retries=0).images.generate(
    model=selected_model, prompt=prompt, size="1024x1024", n=1,
    response_format="b64_json",
)
```

Run image work in a durable application task when the hosting platform cannot hold a long connection. Save the task ID before submission and preserve returned images on completion. Do not automatically repeat generation after timeout, cancellation or download failure: the original request can still be charged and can still complete.

## 异步视频接入

按[视频调用指南](video.md)将报价、创建、查询、下载拆成独立步骤。后端将应用用户、业务订单号、请求摘要、密钥引用与任务号关联。先持久化订单，再发一次创建请求。客户端断开后，后台仍按原任务号查单。将已结算和文件就绪分别展示，不能因为文件暂不可用就再次收费或生成。媒体由服务端鉴权后转发，支持原始字节下载；不要给用户成片额外叠加平台角标，保留原始来源信息。

## Test Matrix

| Scenario | Expected behavior |
|---|---|
| Valid allowed model | Returns or streams the model response |
| Missing server key | Fails during server startup/configuration, not in the browser |
| Browser submits unapproved model | Returns application `400` without calling LTS4AI |
| LTS4AI returns `401`/`403` | Returns sanitized configuration error |
| LTS4AI returns `429` | Returns a rate-limit response or follows a bounded policy |
| Timeout/cancellation | Propagates cancellation and closes the response; does not claim provider cancellation or no charge |
| Image batch | Sends independent `n: 1` requests, retaining each task's result and failure separately |
| Image failure/unknown outcome | Does not automatically repeat generation or assume a refund |
| Video quote over budget | No creation request |
| Video charged, file pending | Poll the same task. Do not submit again. |
| Video download interrupted | Preserve task ID. Retry only the authenticated download. |
| Malformed stream event | Fails safely without exposing headers or secrets |

After mocked tests pass, run the read-only checker. Run one minimal paid inference only when the user explicitly authorizes it and identifies the model.
