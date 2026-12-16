# LTS4AI 视频调用

所有脚本命令均从 Skill 目录执行，Python 3.10+，只用标准库。密钥从运行环境的 `LTS4AI_API_KEY` 读取。网站应由后端代为调用。

## 选模型和查积分

```bash
python scripts/lts4ai.py catalog --kind video
```

从 `openai-video` 能力中选择完整调用名。未配置密钥时只能预览公开目录。配置密钥后可查询本次请求的报价。按秒和按次入口即使名称相近也要分别确认，例如 `seedance-2.5` 与 `seedance-2.5-per-call`。保留大小写与后缀，不将视频模型配置为编程客户端主模型。

将下列内容保存为 UTF-8 的 `video.json`。这里只演示单次请求，其他模型请按实时目录选择规格。

```json
{
  "prompt": "透明玻璃杯中注入热水，逆光微距，蒸汽缓缓升起，镜头平稳。无音乐，无字幕。",
  "seconds": 5,
  "resolution": "768p",
  "ratio": "9:16"
}
```

```bash
python scripts/lts4ai.py video quote --model minimax-h3 --payload video.json
```

报价只调用目录和 `POST /v1/videos/quote`，不会创建任务。返回 `quote.points`（积分）、`billing`（`per_second` 或 `per_request`）、实际规格和 `generation_sent: false`。模型广场标注每秒或每次的积分。`GET /v1/videos/catalog` 返回按完整 ID 索引的 `models`，含 `billing`、`default_resolution` 和各档 `tiers`。先与当前 Key 可见的模型取交集。每一档提供 `resolution`、`min_seconds`、`max_seconds`、`points` 和 `available`。按秒时档位积分是单秒价，按次时是单条价。展示与最终确认都应按所选参数查询报价，报价不锁价，也不保证任务一定受理。

- `--model` 指定完整调用名，脚本将其写入 JSON。同名字段已存在时必须完全一致。`--payload -` 从标准输入读取。JSON 请求体上限 256 KiB。
- 提示词只提供一次，可用顶层 `prompt` 或 `content` 中的一项 `text`。默认最多 1500 个字符，`seedance-2.0-fast-per-call` 最多 15000 个字符。
- 时长选整数 `seconds` 或 `duration`，默认 5 秒。画幅使用 `ratio` 或 `aspect_ratio`，默认 `9:16`，也支持 `16:9`。MiniMax H3 与 Seedance 2.0 Fast 按次入口另支持 `1:1`、`4:3`、`3:4`、`21:9`，H3 还支持 `adaptive`。不要同时给一组别名。`resolution` 省略时使用该入口的默认画质。
- 按次入口在同一画质下时长不改变报价。优先满足用户指定的时长。若用户目标是用固定费用获得最长素材，可比较同档短片与最长时长的报价；若用户要求等长对比，按其指定的统一时长。按秒入口不要擅自延长。

## 首尾帧与多素材

只用获得授权、可直接下载的公开 HTTPS 素材链接。不传本地路径、私有令牌或 Base64。不要擅自上传用户的本地文件。

- 单张首帧可用 `input_reference`，也可用 `first_frame_image` 和可选的 `last_frame_image`。尾帧需要首帧。首尾帧不能和普通参考素材混用。
- 单张普通参考图使用 `reference_image`。多项素材使用有序 `content` 数组，角色为 `reference_image`、`reference_video` 和 `reference_audio`，对应类型为 `image_url`、`video_url` 和 `audio_url`。不混用单图简写和多参考素材。
- 各入口支持的种类、数量、总时长、画质及组合限制不同，先看 `models[完整ID].summary`，再用相同请求报价。通过报价只表示参数初检通过。素材可访问性、实际大小、时长、内容和出片结果还需生成服务核验。

例如，用 `seedance-2.0` 参考两张图。请将示例地址换成实际的公开素材链接。

```json
{
  "seconds": 5,
  "resolution": "720p",
  "ratio": "9:16",
  "content": [
    {"type": "text", "text": "将@图片1中的茶杯放到@图片2的木桌上，镜头缓慢推近。"},
    {"type": "image_url", "role": "reference_image", "image_url": {"url": "https://example.org/cup.jpg"}},
    {"type": "image_url", "role": "reference_image", "image_url": {"url": "https://example.org/table.jpg"}}
  ]
}
```

## 授权后创建一次

用户确认真实生成并指定模型后，按业务订单生成唯一 `--order`（1–128 个 ASCII 字母、数字、`_.:-`）。在发送前保存订单号和原始参数。若有预算，使用明确的积分上限。以下命令中的 30 是示例上限，不代表实时价格或用户授权。

```bash
python scripts/lts4ai.py video submit --model minimax-h3 --payload video.json --order demo-order-001 --max-points 30 --output receipt.json --execute
```

不加 `--execute` 时只报价。加上后先获取同一请求体的报价，超出 `--max-points` 就停止，否则只发送一次创建请求。此上限仅为提交前的客户端检查。`--output` 为可选的新文件，保存脱敏任务回执。兼容入口 `call --endpoint openai-video` 也走同一流程。

创建成功立即保存返回的 `id`，形如 `vid_` 加 32 位小写十六进制字符。不要用订单号替代任务号。`Idempotency-Key` 和参数相同的订单应返回原任务。参数冲突会返回 409。未收到任务号时，先核对订单记录。一定要恢复创建响应时，确认原单后仅能沿用原 Key、原参数和原订单号，不能换号补发。已有任务号就只做 GET。

## 查进度与保存原片

将示例编号替换为回执中的 `id`。使用创建时同一把 Key，即使模型目录变化也能单独查单。查询和下载不会发起新生成。

```bash
python scripts/lts4ai.py video status --task vid_0123456789abcdef0123456789abcdef
python scripts/lts4ai.py video download --task vid_0123456789abcdef0123456789abcdef --wait 1200 --output result.mp4
```

| 返回值 | 后续动作 |
|---|---|
| `queued` 或 `in_progress` | 继续查原任务。部分模型的进度可能为 0、回退或提前到 100%。 |
| `in_progress` 且 `billing_status=charged` | 已结算，文件取回中。保留原任务号等待，禁止再次提交。 |
| `completed` | 及时下载。脚本校验完整 MP4 响应，保留原文件字节，返回字节数和 SHA-256。 |
| `failed` | 终止本轮。`held` 表示预扣待核，`released` 表示已释放，`charged` 表示已结算。不要仅凭失败推断退款。 |

`--wait` 设置轮询时间窗口（秒），默认只查一次，非零时每隔约 10 秒查一次。`status` 返回当前状态，`download` 尚未就绪时退出码为 4。重新运行原任务的下载命令即可。失败、HTTP 异常或文件校验异常时退出码为 1。文件名必须未被占用。下载中断或遇到 502、503 时，只重试原任务查询与下载，不重新生成。

## 应用端 HTTP 约定

| 动作 | 接口 |
|---|---|
| 免费报价 | `POST /v1/videos/quote` |
| 提交一次 | `POST /v1/videos`，请求头 `Idempotency-Key` |
| 查询 | `GET /v1/videos/{id}` |
| 下载 | `GET /v1/videos/{id}/content` |

保持 Bearer 密钥在服务端。每个业务用户只能查看其自有任务，前端不要直接决定可访问的任务 ID。下载时按本站来源和任务号构造固定路径，不跟随跳转，不访问响应里的外部链接。完整下载要求 200；自行实现定位播放时可使用 Range 和 206，并核对 Content-Range。脚本只保存完整文件。

使用兼容协议的已有应用也可用 `POST /v1/video/generations` 和 `GET /v1/video/generations/{task_id}`。该查询的成功状态是 `succeeded`，下载仍用复数 `/v1/videos/{id}/content`。两套协议只选一套提交。
