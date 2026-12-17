# LTS4AI 视频操作

## 从用户附件到人民币报价

命令由助手运行。用户说“用这张商品图生成视频”且已有一个商品图文件时，保留该附件，不要要求用户找图片直链。明确要用附件即可按下述方式在本站临时上传。只问价格时用目录，不上传附件。

1. 使用 `python scripts/lts4ai.py catalog --kind video` 看公开档位。没有 Key 时可看公开信息，不能声称已验证该账号的权限。
2. 按用户的要求在本机准备 UTF-8 的 `video.json`。示例仅用于核价，不代表所有模型都支持这些规格。

```json
{"prompt":"从产品正面缓慢推近，保留罐身文字与比例，窗边自然光。","seconds":15,"resolution":"768p","ratio":"9:16"}
```

3. 本地图片作为普通参考时执行下面一条命令。助手把示例文件替换为用户已经提供的实际附件。允许标准输入 `--payload -` 及含中文和空格的文件名。

```text
python scripts/lts4ai.py --connect video quote --model minimax-h3-15s --payload video.json --image "主图1.jpg"
```

脚本只读选定文件，检查类型和大小，通过正式站验证上传权限，取得单文件上传许可，分片传至 LTS4AI 的临时素材服务。链接约 6 小时有效。不会把 API Key 发到素材域名。授权页、素材上传和核价都不会创建付费任务。不要将临时链接、签名、密钥或上传许可贴给用户。

4. 检查 `generation_sent=false`、`quote.currency=CNY`、`quote.amount_cny` 与 `quote.materials`。例如图生视频使用 1 张普通参考图时，`images=1`、`first_frame=0`。以实时总价为准，不从目录默认的 5 秒样价推断，不将已是人民币的金额再次换算。普通用户只需看到类似「MiniMax H3，已带入 1 张参考图，15 秒竖屏，合计 ¥{本次报价}，尚未扣款。确认生成吗？」已明确授权同一任务和充足预算时，无需重复确认。
5. 上传失败就停下，说明是格式、网络、权限还是服务错误，保留文件。不要改成纯文本、不要尝试外部图床。不要把本地路径写入 URL 字段。只在明确要求普通参考模式时用 `--reference-image`，避免将首帧与普通参考混为一谈。

## 文件与素材模式

- 一次任务只用一个完整 ID。创建前核对实时目录与该用户的权限。旧入口只查询历史任务，不能用新型号重提旧单。
- --image 为普通参考图，可灵按秒单图作为首帧。严格首尾帧使用 --first-frame 和 --last-frame。仅在当前规格支持时启用，不转换已明确的角色。
- 可重复使用 --reference-image、--reference-video 和 --reference-audio。允许 JPG、PNG、WebP（30 MiB），MP4、MOV、WebM（200 MiB），WAV、MP3、M4A（15 MiB）。素材编号在各自类型内从 1 开始。不要将用户文件传给外部图床。
- 只将用户明确指定的文件作为参数，不从未知 JSON 自动读取本地路径。用户已有的 HTTPS 素材可以用 content 数组传递，文字用 text，图片、视频、音频分别用 image_url、video_url、audio_url，角色为 reference_image、reference_video、reference_audio。
- 需要复现动作时，核对请求中确实有参考视频。明确猫咪、动作顺序与商品结构分别来自哪份素材。保留原始视频和所有音轨，剪辑或翻译使用另存的副本。不要因模型不支持某种素材就忽略它。
- HappyWan 按秒入口的参考视频须上传本站，限 MP4 或 MOV。计费按输出和实测参考时长合计，参考总时长不能超过 30 秒。确认金额以带全部附件的免费报价为准。

## 视频入口

具体清晰度、可用性和价格先查 catalog --kind video。模型下架或规格不匹配就停止，不能自动换模。

| API 名 | 档位和秒数 | 参考上限（图片 / 视频 / 音频） | 说明 |
|---|---|---|---|
| `seedance-2.5-720p-pro` | 720p 5–30s | 30 / 10 / 10 | 按次，多素材合计最多 30 项 |
| `minimax-h3-15s` | 768p 15s | 7 / 3 / 3 | 按次，普通参考图，使用 @image1、@video1、@audio1 |
| `minimax-h3-30s` | 672p 30s | 9 / 3 / 3 | 按次，普通参考图，使用 @image1、@video1、@audio1 |
| `seedance-2.0-fast-720p` | 720p 4–15s | 9 / 0 / 0 | 按次 |
| `seedance-2.0-mini` | 480p 4–15s、720p 4–15s | 9 / 3 / 3 | 按次 |
| `seedance-2.0-720p-standard` | 720p 4–15s | 9 / 0 / 3 | 按次 |
| `seedance-2.0-720p-extended` | 720p 4–15s | 9 / 0 / 3 | 按次 |
| `seedance-2.5-720p-max` | 720p 5–30s | 30 / 10 / 10 | 按次 |
| `seedance-2.5-480p-standard` | 480p 4–30s | 30 / 0 / 10 | 按秒 |
| `seedance-2.5-720p-standard` | 720p 4–30s | 30 / 0 / 10 | 按秒 |
| `seedance-2.5-720p-ref` | 720p 5–30s | 30 / 0 / 10 | 按秒，至少一份参考 |
| `seedance-2.5-480p-plus` | 480p 4–30s | 30 / 0 / 10 | 按秒 |
| `seedance-2.5-720p-plus` | 720p 4–30s | 30 / 0 / 10 | 按秒 |
| `seedance-2.5-720p-extended` | 720p 4–30s | 30 / 0 / 10 | 按秒 |
| `happywan-standard` | 480p 2–45s、720p 2–45s、1080p 2–45s | 50 / 10 / 10 | 按秒，另计参考视频时长 |
| `happywan-flex` | 480p 4–45s、720p 4–45s、1080p 4–45s | 50 / 10 / 10 | 按秒，另计参考视频时长，音频需画面 |
| `happywan-per-call` | 480p 4–40s、720p 4–20s | 50 / 10 / 10 | 按次，音视频合计最多 10 段 |
| `kling-4.5-480p` | 480p 4–45s | 0 / 0 / 0 | 按秒，支持首尾帧 |
| `kling-4.5-1080p` | 1080p 4–45s | 0 / 0 / 0 | 按秒，支持首尾帧 |
| `kling-4.5-per-call` | 480p 4–45s、1080p 4–45s | 6 / 0 / 0 | 按次，按顺序标记 [@图一] |
| `muse-video-2.0-720p` | 720p 4–20s | 20 / 5 / 5 | 按次 |

## 动作参考示例

请求文件使用 UTF-8 JSON，示例 {"prompt":"按参考视频的先后顺序演示，保留参考图中的网眼布料和挂钩。","resolution":"720p","seconds":30,"ratio":"9:16"}。

    python scripts/lts4ai.py --connect video quote --model seedance-2.5-720p-pro --payload motion.json --reference-image 商品.png --reference-video 动作.mp4

确认 images=1、videos=1，再向用户说明价格。此示例不会发起生成。

## 授权后创建一次

桌面助手提交时必须带上报价编号和人民币上限。确认后为这笔任务生成唯一的 `--order` 并持久化，重复使用原来的附件和同一 JSON。用实际报价的 `quote_id` 与确认的人民币上限替换下面的占位内容。CONFIRMED_CNY 必须填写本次获准的人民币上限。旧订单仍显示原单金额，不能用当前单价回算。没有授权时不要执行本节命令。

```text
python scripts/lts4ai.py --connect video submit --model minimax-h3-15s --payload video.json --image "主图1.jpg" --confirm-quote QUOTE_ID --max-cny CONFIRMED_CNY --order ORDER_ID --output receipt.json --execute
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
