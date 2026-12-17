"""LTS4AI 异步视频命令。只通过 lts4ai.py 注册，不单独读取密钥。"""

import argparse
import hashlib
from decimal import Decimal, InvalidOperation

import lts4ai_assets
import lts4ai_auth
import http.client
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request

from check_lts4ai import NoRedirect


ROOT = "/v1/videos"
TASK_ID = re.compile(r"vid_[0-9a-f]{32}")
ORDER = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
MAX_VIDEO = 144 * 1024 * 1024


def register(commands):
    video = commands.add_parser("video", help="视频报价、提交、查询和下载")
    actions = video.add_subparsers(dest="action", required=True)
    quote = actions.add_parser("quote", help="仅查本次规格的人民币价格")
    submit = actions.add_parser("submit", help="默认只报价，--execute 才创建任务")
    for cmd in (quote, submit):
        cmd.add_argument("--model", required=True, help="完整模型 ID")
        cmd.add_argument("--payload", required=True, help="UTF-8 JSON 文件或 -")
        lts4ai_assets.add_files(cmd)
    submit.add_argument("--execute", action="store_true", help="按报价提交一次，可能产生费用")
    submit.add_argument("--order", help="业务订单号，提交时必填，作为 Idempotency-Key")
    submit.add_argument("--max-points", type=float, help=argparse.SUPPRESS)
    submit.add_argument("--max-cny", help="本次最高人民币金额，例 1.95")
    submit.add_argument("--confirm-quote", help="核对上一次免费报价的 quote_id，原参数或金额改变时停止")
    submit.add_argument("--output", type=Path, help="保存脱敏任务回执，用新文件名")
    status = actions.add_parser("status", help="查询原任务，无需再次提交提示词")
    download = actions.add_parser("download", help="确认原任务完成后保存 MP4")
    download.add_argument("--output", required=True, type=Path, help="新的本地 MP4 路径")
    for cmd in (status, download):
        cmd.add_argument("--task", required=True, help="原任务的 vid_ 编号")
        cmd.add_argument("--wait", type=int, default=0, help="轮询最长秒数，默认只查一次")


def _unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("视频 JSON 含重复字段")
        obj[k] = v
    return obj


def _payload(args, origin=None, key=None):
    raw = sys.stdin.read() if args.payload == "-" else Path(args.payload).read_text(encoding="utf-8-sig")
    obj = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(obj, dict) or obj.get("model", args.model) != args.model:
        raise ValueError("请检查 JSON 对象和完整模型 ID")
    obj["model"] = args.model
    if args.model in ("minimax-h3-15s", "minimax-h3-30s") and not ({"seconds", "duration"} & obj.keys()):
        obj["seconds"] = 15 if args.model.endswith("-15s") else 30
    lts4ai_assets.attach(obj, lts4ai_assets.local_files(args), origin, key)
    content = obj.get("content", [])
    if not isinstance(content, list) or ("content" in obj and not content):
        raise ValueError("content 应为非空数组")
    if not all(isinstance(item, dict) for item in content):
        raise ValueError("content 中的每一项须为对象")
    texts = [item.get("text") for item in content if item.get("type") == "text"]
    if "prompt" in obj:
        texts.append(obj["prompt"])
    optional = args.model in ("kling-4.5-480p", "kling-4.5-1080p") and any(
        k in obj for k in ("first_frame_image", "input_reference", "image"))
    if not texts and optional:
        texts.append("")
    if len(texts) != 1 or not isinstance(texts[0], str) or (not texts[0].strip() and not optional):
        raise ValueError("仅提供一个提示词，使用 prompt 或 content 中的 text")
    first = sum(k in obj for k in ("input_reference", "first_frame_image", "image"))
    last = int("last_frame_image" in obj)
    refs = int("reference_image" in obj)
    for item in content:
        if item.get("role") == "first_frame":
            first += 1
        elif item.get("role") == "last_frame":
            last += 1
        elif item.get("type") != "text":
            refs += 1
    if first > 1 or last > first or (first and refs) or ("reference_image" in obj and refs > 1):
        raise ValueError("请检查首尾帧数量，首尾帧与普通参考素材不可混用")
    for a, b in (("seconds", "duration"), ("ratio", "aspect_ratio")):
        if a in obj and b in obj:
            raise ValueError(f"{a} 和 {b} 不能同时传入")
    _materials(obj)
    body = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(body) > 256 * 1024:
        raise ValueError("视频请求体超过 256 KiB")
    return body


def _request(origin, key, path, body=None, order=None):
    headers = {"Authorization": "Bearer " + key, "User-Agent": "LTS4AI-video-client/1.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if order is not None:
        headers["Idempotency-Key"] = order
    req = urllib.request.Request(origin + path, data=body, headers=headers)
    return urllib.request.build_opener(NoRedirect()).open(req, timeout=180 if path.endswith("/content") else 30)


def _json(response):
    raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("视频接口响应过大")
    data = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError("视频接口响应格式异常")
    return data


def _materials(obj):
    links = []
    for field, role in (("first_frame_image", "first_frame"), ("input_reference", "first_frame"),
                        ("image", "first_frame"), ("last_frame_image", "last_frame"),
                        ("reference_image", "reference_image")):
        if field in obj:
            links.append((role, obj[field]))
    for item in obj.get("content", []):
        if item.get("type") == "text":
            continue
        field = item.get("type")
        if field not in ("image_url", "video_url", "audio_url") or not isinstance(item.get(field), dict):
            raise ValueError("素材数据不完整，未提交")
        links.append((item.get("role"), item[field].get("url")))
    counts = {"images": 0, "videos": 0, "audios": 0, "first_frame": 0, "last_frame": 0}
    for role, url in links:
        if not isinstance(url, str) or not url.startswith("https://"):
            raise ValueError("请用 --image 等附件参数传本地文件，助手会处理临时上传。未提交。")
        if role in ("first_frame", "last_frame"):
            counts[role] += 1
            counts["images"] += 1
        elif role in ("reference_image", "reference_video", "reference_audio"):
            counts[role[10:] + "s"] += 1
        else:
            raise ValueError("请核对参考素材角色，未提交")
    return counts


def _decimal(value):
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise ValueError("未取得有效人民币价格，已停止")
    return Decimal(str(value))


def _yuan(data):
    if data.get("currency") not in (None, "CNY"):
        raise ValueError("报价币种异常，已停止")
    if "amount_cny" in data:
        if data.get("currency") != "CNY":
            raise ValueError("报价缺少币种，已停止")
        amount = _decimal(data["amount_cny"])
        if "points" in data and abs(_decimal(data["points"]) / 45 - amount) > Decimal("0.00000001"):
            raise ValueError("报价金额不一致，已停止")
        return amount
    return _decimal(data.get("points")) / 45


def money(data):
    return {"currency": "CNY", "amount_cny": float(_yuan(data))}


def _limit(args):
    val = getattr(args, "max_cny", None)
    if val is None:
        return None
    if args.max_points is not None:
        raise ValueError("只能指定一个预算上限，请使用 --max-cny")
    try:
        result = Decimal(val)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("预算必须是非负人民币金额") from None
    if not result.is_finite() or result < 0:
        raise ValueError("预算必须是非负人民币金额")
    return result


def _task(data, expected_id=None, model=None):
    tid = data.get("id", data.get("task_id"))
    if (not isinstance(tid, str) or not TASK_ID.fullmatch(tid)
            or data.get("task_id", tid) != tid or (expected_id and tid != expected_id)
            or (model and data.get("model") != model)):
        raise ValueError("任务编号或模型不匹配，请核对原单")
    if data.get("status") not in ("queued", "in_progress", "completed", "failed"):
        raise ValueError("任务状态不明确，请继续核对原单")
    if data.get("billing_status") not in ("held", "charged", "released"):
        raise ValueError("结算状态不明确，请继续核对原单")
    job = {"id": tid, "status": data["status"], "billing_status": data["billing_status"],
           **money(data)}
    if isinstance(data.get("model"), str) and re.fullmatch(r"[\w.-]{1,96}", data["model"]):
        job["model"] = data["model"]
    if job["status"] == "in_progress" and job["billing_status"] == "charged":
        job["retrieving"] = True
    if data.get("message") == "结果核对中，请勿重新生成":
        job["reconciling"] = True
    if type(data.get("progress")) is int and 0 <= data["progress"] <= 100:
        job["progress"] = data["progress"]
    return job


def _new_file(path):
    if path and (not path.parent.is_dir() or os.path.lexists(path)):
        raise ValueError("请使用已有目录下的新文件名，避免覆盖回执或成片")


def _complete_mp4(path, total):
    # A chunked transfer can end without a Content-Length. Verify outer box boundaries.
    with path.open("rb") as f:
        kinds = set()
        while f.tell() < total:
            start = f.tell()
            header = f.read(8)
            if len(header) != 8 or (not start and header[4:] != b"ftyp"):
                return False
            size = int.from_bytes(header[:4], "big")
            if size == 1:
                extended = f.read(8)
                if len(extended) != 8:
                    return False
                size = int.from_bytes(extended, "big")
            elif size == 0:
                size = total - start
            if size < f.tell() - start or start + size > total:
                return False
            if header[4:] in (b"moov", b"mdat") and size > f.tell() - start:
                kinds.add(header[4:])
            f.seek(start + size)
        return kinds == {b"moov", b"mdat"}


def save_mp4(response, output):
    """只保存完整 MP4。保留原始字节，独占发布，失败时清理临时文件。"""
    _new_file(output)
    if (response.status != 200 or response.headers.get_content_type() != "video/mp4"
            or response.headers.get("Content-Range") is not None):
        raise ValueError("未返回完整 MP4，请稍后下载原任务")
    sizes = response.headers.get_all("Content-Length", [])
    if sizes and (len(sizes) != 1 or not re.fullmatch(r"[0-9]{1,10}", sizes[0])
                  or not 512 < int(sizes[0]) <= MAX_VIDEO):
        raise ValueError("视频长度无效")
    total = 0
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        tmp = Path(folder) / "content.part"
        with tmp.open("xb") as f:
            while chunk := response.read(256 * 1024):
                total += len(chunk)
                if total > MAX_VIDEO:
                    raise ValueError("文件过大")
                digest.update(chunk)
                f.write(chunk)
        if total <= 512 or (sizes and total != int(sizes[0])):
            raise ValueError("文件不完整，请重新下载原任务")
        if not _complete_mp4(tmp, total):
            raise ValueError("MP4 结构异常，请重新下载原任务")
        # Same filesystem, no replacement even if another writer won the race.
        os.link(tmp, output)
    return {"bytes": total, "sha256": digest.hexdigest()}


def _create(args, origin, key, entries):
    selected = next((row for row in entries if row["id"] == args.model), None)
    if not selected or selected["endpoints"].get("openai-video") != ROOT:
        raise ValueError("当前密钥没有该视频入口，请用 catalog --kind video 核对")
    types = selected["token_endpoint_types"]
    if types is not None and (not isinstance(types, list) or "openai-video" not in types):
        raise ValueError("鉴权目录与视频能力声明不一致，请核对模型")
    execute = args.action == "submit" and args.execute
    maximum = _limit(args)
    if execute:
        if not args.order or not ORDER.fullmatch(args.order):
            raise ValueError("付费提交必须提供有效的 --order 业务订单号")
        if args.max_points is not None and (not math.isfinite(args.max_points) or args.max_points < 0):
            raise ValueError("旧版预算无效，请使用 --max-cny 并指定人民币金额")
        if (args.connect or lts4ai_assets.local_files(args)) and (
                maximum is None or not re.fullmatch(r"[0-9a-f]{64}", args.confirm_quote or "")):
            raise ValueError("请先带上原素材免费核价，提交时沿用 --confirm-quote 和 --max-cny。未生成。")
        _new_file(args.output)
    body = _payload(args, origin, key)
    with _request(origin, key, ROOT + "/quote", body) as r:
        quote = _json(r)
    if (quote.get("model") != args.model or quote.get("billing") not in ("per_second", "per_request")
            or type(quote.get("seconds")) is not int or not 1 <= quote["seconds"] <= 60
            or quote.get("ratio") not in ("9:16", "16:9", "1:1", "3:4", "4:3", "21:9", "adaptive", "auto")
            or not isinstance(quote.get("resolution"), str)
            or not re.fullmatch(r"[0-9]{1,4}[pk]", quote["resolution"])):
        raise ValueError("视频报价不完整或型号不符，已停止")
    requested = json.loads(body)
    seconds = requested.get("seconds", requested.get("duration", 5))
    if (str(seconds) != str(quote["seconds"])
            or requested.get("resolution", quote["resolution"]) != quote["resolution"]
            or requested.get("ratio", requested.get("aspect_ratio", "9:16")) != quote["ratio"]):
        raise ValueError("报价和请求的时长、分辨率或画幅不一致，已停止")
    price = _yuan(quote)
    preview = {k: quote[k] for k in ("model", "seconds", "resolution", "ratio", "billing")}
    preview.update(money(quote))
    preview["materials"] = _materials(requested)
    canonical = json.dumps([origin, hashlib.sha256(key.encode()).hexdigest(), requested, preview],
                           sort_keys=True, separators=(",", ":")).encode()
    preview["quote_id"] = hashlib.sha256(canonical).hexdigest()
    if execute and getattr(args, "confirm_quote", None) is not None and args.confirm_quote != preview["quote_id"]:
        print(json.dumps({"quote": preview, "generation_sent": False}))
        raise ValueError("调用账号、素材、参数或金额有变化，请重新确认报价，未提交")
    if not execute:
        print(json.dumps({"quote": preview, "generation_sent": False}))
        return 0
    if ((maximum is not None and price > maximum) or
            (args.max_points is not None and
             (_decimal(quote["points"]) if "points" in quote else price * 45) > Decimal(str(args.max_points)))):
        print(json.dumps({"quote": preview, "generation_sent": False}))
        raise ValueError("本次报价超过授权上限，未提交生成")
    print("请保留 --order 和原参数。响应不明时不要换订单号重发。", file=sys.stderr, flush=True)
    with _request(origin, key, ROOT, body, args.order) as response:
        job = _task(_json(response), model=args.model)
    print(json.dumps(job), flush=True)
    if args.output:
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(job, f)
    return 1 if job["status"] == "failed" else 0


def _existing(args, origin, key):
    if not TASK_ID.fullmatch(args.task) or not 0 <= args.wait <= 86400:
        raise ValueError("请提供原始 vid_ 任务号，--wait 在 0 至 86400 秒之间")
    if args.action == "download":
        _new_file(args.output)
    # Never follow a URL from the response. Keep the original service and task ID.
    path = ROOT + "/" + args.task
    deadline = time.monotonic() + args.wait
    while True:
        with _request(origin, key, path) as r:
            job = _task(_json(r), expected_id=args.task)
        if job["status"] in ("completed", "failed") or time.monotonic() + 10 > deadline:
            break
        time.sleep(10)
    if args.action == "download" and job["status"] == "completed":
        with _request(origin, key, path + "/content") as r:
            job["file"] = save_mp4(r, args.output)
    print(json.dumps(job))
    if job["status"] == "failed":
        return 1
    if args.action == "download" and "file" not in job:
        return 4
    return 0


def run(args, origin, key, entries=None):
    if not key:
        raise ValueError("请先由助手打开 LTS4AI 连接页")
    try:
        if args.action in ("status", "download"):
            return _existing(args, origin, key)
        return _create(args, origin, key, entries)
    except urllib.error.HTTPError as e:
        print(f"视频接口 HTTP {e.code}，请检查原订单和权限，勿重复生成。", file=sys.stderr)
    except (OSError, http.client.HTTPException, json.JSONDecodeError, UnicodeError, RecursionError):
        print("视频请求或文件处理未完成，请保留原订单号或任务号，勿重复生成。", file=sys.stderr)
    return 1
