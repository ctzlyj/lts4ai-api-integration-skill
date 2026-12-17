# LTS4AI 视频操作

## 从用户附件到人民币报价

命令由助手运行。用户说“用这张商品图生成视频”且已有一个商品图文件时，保留该附件，不要要求用户找图片直链。明确要用附件即可按下述方式在本站临时上传。只问价格时用目录，不上传附件。

1. 使用 `python scripts/lts4ai.py catalog --kind video` 看公开档位。没有 Key 时可看公开信息，不能声称已验证该账号的权限。
2. 按用户的要求在本机准备 UTF-8 的 `video.json`。示例仅用于核价，不代表所有模型都支持这些规格。

```json
{"prompt":"从产品正面缓慢推近，保留罐身文字与比例，窗边自然光。","seconds":15,"resolution":"768p","ratio":"9:16"}
```

3. 本地图片作为首帧时执行下面一条命令。助手把示例文件替换为用户已经提供的实际附件。允许标准输入 `--payload -` 及含中文和空格的文件名。

```text
python scripts/lts4ai.py --connect video quote --model minimax-h3 --payload video.json --image "主图1.jpg"
```

脚本只读选定文件，检查类型和大小，通过正式站验证上传权限，取得单文件上传许可，分片传至 LTS4AI 的临时素材服务。链接约 6 小时有效。不会把 API Key 发到素材域名。授权页、素材上传和核价都不会创建付费任务。不要将临时链接、签名、密钥或上传许可贴给用户。

4. 检查 `generation_sent=false`、`quote.currency=CNY`、`quote.amount_cny` 与 `quote.materials`。例如图生视频有 1 张首帧时，`images=1`、`first_frame=1`。以实时总价为准，不从目录默认的 5 秒样价推断，不将已是人民币的金额再次换算。普通用户只需看到类似「MiniMax H3，已带入 1 张首帧，15 秒竖屏，合计 ¥1.95，尚未扣款。确认生成吗？」已明确授权同一任务和充足预算时，无需重复确认。
5. 上传失败就停下，说明是格式、网络、权限还是服务错误，保留文件。不要改成纯文本、不要尝试外部图床。不要把本地路径写入 URL 字段。只在明确要求普通参考模式时用 `--reference-image`，避免将首帧与普通参考混为一谈。

## 文件与素材模式

- `--image 文件` 在 H3 或 Grok 单张图且无其他普通参考时作为首帧。其余按普通参考图处理。显式首尾帧使用 `--first-frame 文件` 与可选的 `--last-frame 文件`。
- 普通素材可重复使用 `--reference-image 文件`、`--reference-video 文件`、`--reference-audio 文件`，各类按输入顺序编号。支持 JPG、PNG、WebP（30 MiB 内）、MP4、MOV、WebM（200 MiB 内）、WAV、MP3、M4A（15 MiB 内）。上传支持不等于每种模型、每个时长都支持该组合。先查实时规格。明确要求混合参考时按原要求报价，不能把被拒绝的组合当成验证通过。
- H3 的参考图在提示词中用 `<Picture 1>` 等按顺序指代，Seedance 可用 `@图片1`、`@视频1`、`@音频1`。普通参考和首尾帧互斥。用户没有可读附件时只请其附上原图即可。
- 使用本地附件时 JSON 只放提示词和规格。只接受用户明确指定的素材。不要从未知 JSON 自动读取本地路径。网页直链的写法见下方。
- `GET /v1/videos/catalog` 按精确模型 ID 返回 `billing` 和 `tiers`。每档的 `amount_cny` 对应每秒或每次的人民币单价，`POST /v1/videos/quote` 才是这笔订单的总价。按次同档延长不加价，按秒不擅自延长。模型 ID 中的按次后缀不可省略。

- `--model` 指定完整调用名，脚本将其写入 JSON。同名字段已存在时必须完全一致。`--payload -` 从标准输入读取。JSON 请求体上限 256 KiB。
- 提示词只提供一次，可用顶层 `prompt` 或 `content` 中的一项 `text`。默认最多 1500 个字符，`seedance-2.0-fast-per-call` 最多 15000 个字符。
- 时长选整数 `seconds` 或 `duration`，默认 5 秒。画幅使用 `ratio` 或 `aspect_ratio`，默认 `9:16`，也支持 `16:9`。MiniMax H3 与 Seedance 2.0 Fast 按次入口另支持 `1:1`、`4:3`、`3:4`、`21:9`，H3 还支持 `adaptive`。不要同时给一组别名。`resolution` 省略时使用该入口的默认画质。
- 按次入口在同一画质下时长不改变报价。优先满足用户指定的时长。若用户目标是用固定费用获得最长素材，可比较同档短片与最长时长的报价；若用户要求等长对比，按其指定的统一时长。按秒入口不要擅自延长。

## 首尾帧与多素材

用户已经提供可直接下载的 HTTPS 链接时，才需要下面的 JSON 表达方式。对于本地文件，使用上面的附件参数即可。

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

桌面助手提交时必须带上报价编号和人民币上限。确认后为这笔任务生成唯一的 `--order` 并持久化，重复使用原来的附件和同一 JSON。用实际报价的 `quote_id` 与确认的人民币上限替换下面的占位内容。没有授权时不要执行本节命令。

```text
python scripts/lts4ai.py --connect video submit --model minimax-h3 --payload video.json --image "主图1.jpg" --confirm-quote QUOTE_ID --max-cny 1.95 --order ORDER_ID --output receipt.json --execute
```

提交前会再次核价。附件、调用账号、参数或价格变化、超预算均应停止，不能跳过检查。程序没有收到明确回执时，先核对原单。不要换订单号重发。通知用户时区分报价、预扣、已结算、已释放。保留原任务号。

## 查进度与保存原片

将示例编号替换为回执中的 `id`。使用创建时同一把 Key，即使模型目录变化也能单独查单。查询和下载不会发起新生成。

```bash
python scripts/lts4ai.py video status --task vid_0123456789abcdef0123456789abcdef
python scripts/lts4ai.py video download --task vid_0123456789abcdef0123456789abcdef --wait 1200 --output result.mp4
```

| 返回值 | 后续动作 |
|---|---|
| `queued` 或 `in_progress` | 继续查原任务。没有进度数字时显示等待。reconciling 为真时告知结果待核对，不能建议重发。 |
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
