"""First-party, expiring video assets. Only explicit file arguments may read local files."""
from pathlib import Path
import hashlib
import json
import os
import re
import urllib.request
import urllib.error

from lts4ai_auth import ORIGIN, DenyRedirect, json_request

MEDIA = "https://image.ctzlyj.com/skill-media/"
PART = 4 * 1024 * 1024
FORMATS = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp",
           "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm",
           "mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4"}
LIMIT = {"image": 30, "audio": 15, "video": 200}


def file_info(source, kind):
    path = Path(source)
    if not path.is_file() or path.is_symlink():
        raise ValueError("无法读取指定素材，请选取本机的普通文件。")
    ext = path.suffix.lower().lstrip(".")
    if ext == "jpeg":
        ext = "jpg"
    mime = FORMATS.get(ext, "")
    if not mime.startswith(kind + "/"):
        raise ValueError("素材类型不匹配，请使用 JPG、PNG、WebP、MP4、MOV、WebM、WAV、MP3 或 M4A。")
    if not 0 < path.stat().st_size <= LIMIT[kind] * 1024 * 1024:
        raise ValueError("文件为空或过大。图片最多 30 MB、音频 15 MB、视频 200 MB。")
    return path, mime, ext


def ticket(key, model, path, mime):
    size = path.stat().st_size
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(PART), b""):
            h.update(part)
    return json_request("/skill-connect/upload", {"model": model, "mime": mime, "size": size,
                        "sha256": h.hexdigest()}, key)


def upload(origin, key, model, source, kind):
    if origin != ORIGIN:
        raise ValueError("本机素材仅通过 LTS4AI 正式站上传，未发送。")
    path, mime, ext = file_info(source, kind)
    try:
        with path.open("rb") as f:
            length = os.fstat(f.fileno()).st_size
            proof = ticket(key, model, path, mime)
            ident, permit = proof["id"], proof["ticket"]
            if not re.fullmatch(r"[0-9a-f]{64}", ident) or not re.fullmatch(r"[\w-]{50,1400}\.[\w-]{86}", permit):
                raise ValueError("素材授权无效")
            sender = urllib.request.build_opener(DenyRedirect())
            n = 0
            while n < length:
                f.seek(n)
                part = f.read(min(PART, length - n))
                if not part:
                    raise ValueError("素材在上传过程中被修改")
                req = urllib.request.Request(MEDIA + "receive", data=part, headers={
                    "Authorization": "Bearer " + permit, "X-File-Offset": str(n),
                    "Content-Type": "application/octet-stream"}, method="POST")
                with sender.open(req, timeout=110) as r:
                    receipt = json.loads(r.read(8193))
                if (receipt.get("id") != ident or type(receipt.get("offset")) is not int or
                        not n < receipt["offset"] <= length):
                    raise ValueError("素材上传回执异常")
                n = receipt["offset"]
            url = receipt["url"]
            prefix = MEDIA + ident + "." + ext + "?signature="
            if not isinstance(url, str) or not re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_-]{43}", url):
                raise ValueError("素材链接校验失败")
            return url
    except Exception as exc:
        status = f"（HTTP {exc.code}）" if isinstance(exc, urllib.error.HTTPError) else ""
        raise ValueError("本站素材上传未完成" + status + "，没有报价或提交。请核对文件格式和网络，保留原素材重试。") from None


def add_files(cmd):
    cmd.add_argument("--image", action="append", default=[], help="用户指定的本地图片，可重复。H3 或 Grok 单图默认作首帧")
    cmd.add_argument("--reference-image", action="append", default=[], help="本地普通参考图，可重复")
    cmd.add_argument("--reference-video", action="append", default=[], help="本地参考视频，可重复")
    cmd.add_argument("--reference-audio", action="append", default=[], help="本地参考音频，可重复")
    cmd.add_argument("--first-frame", help="本地首帧图片")
    cmd.add_argument("--last-frame", help="本地尾帧图片，需同时指定首帧")


def local_files(args):
    if not getattr(args, "image", None) and not any(getattr(args, name, None) for name in
            ("reference_image", "reference_video", "reference_audio", "first_frame", "last_frame")):
        return []
    first, last = args.first_frame, args.last_frame
    images, videos, audios = args.image + args.reference_image, args.reference_video, args.reference_audio
    if args.image and len(images) == 1 and not videos and not audios and not first and args.model in (
            "minimax-h3", "grok-imagine-video-1.5"):
        first, images = images[0], []
    if last and not first:
        raise ValueError("使用尾帧时请同时提供首帧")
    if first and (images or videos or audios):
        raise ValueError("首尾帧不能与普通参考图、音频或视频混用")
    if first:
        return [("first_frame", first)] + ([("last_frame", last)] if last else [])
    return ([("reference_image", f) for f in images] + [("reference_video", f) for f in videos] +
            [("reference_audio", f) for f in audios])


def attach(obj, files, origin, key):
    if not files:
        return
    if any(k in obj for k in ("input_reference", "image", "first_frame_image", "last_frame_image", "reference_image")):
        raise ValueError("请避免重复传入本地文件和素材链接")
    if "content" in obj and (not isinstance(obj["content"], list) or len(obj["content"]) != 1 or
                              not isinstance(obj["content"][0], dict) or obj["content"][0].get("type") != "text"
                              or "prompt" in obj):
        raise ValueError("本地附件请配合一个提示词，不能重复混入其他素材链接")
    if "content" in obj:
        obj["prompt"] = obj.pop("content")[0].get("text")
    if not isinstance(obj.get("prompt"), str) or not obj["prompt"].strip():
        raise ValueError("请提供提示词，未上传素材")
    model = obj["model"]
    if len(obj["prompt"]) > (15000 if model == "seedance-2.0-fast-per-call" else 1500):
        raise ValueError("提示词超长，未上传素材")
    quality = obj.get("resolution")
    frames = files[0][0] == "first_frame"
    counts = [sum(role == "reference_" + kind for role, _ in files) for kind in ("image", "video", "audio")]
    limits = {"minimax-h3": (9, 3, 3, 12), "grok-imagine-video-1.5": (0, 0, 0, 0),
              "happywan-second": (50, 0, 10, 60 if quality in (None, "480p") else 50),
              "happywan-prime": (50, 0, 10, 50), "seedance-2.0": (9, 3, 3, 15),
              "seedance-2.0-fast": (9, 3, 3, 15), "seedance-2.0-fast-per-call": (9, 0, 3, 12),
              "seedance-2.5": (30, 10, 10, 50), "seedance-2.5-per-call": (30, 0, 10, 40)}
    if model not in limits:
        raise ValueError("该模型尚无本机素材规则，未上传")
    lim = limits[model]
    if frames and not (model in ("minimax-h3", "seedance-2.0") or
                       model == "happywan-second" and quality in (None, "480p") or
                       model == "grok-imagine-video-1.5" and len(files) == 1):
        raise ValueError("当前模型或规格不支持所选首尾帧，未上传")
    if (any(x > y for x, y in zip(counts, lim)) or sum(counts) > lim[3] or
            counts[2] and not counts[0] + counts[1] and model in ("happywan-second", "seedance-2.0", "seedance-2.5-per-call")):
        raise ValueError("当前规格不支持这组素材，请核对种类与数量。未上传、未提交。")
    kinds = {"first_frame": "image", "last_frame": "image", "reference_image": "image",
             "reference_audio": "audio", "reference_video": "video"}
    for role, source in files:
        file_info(source, kinds[role])
    if not frames:
        obj["content"] = [{"type": "text", "text": obj.pop("prompt")}]
    for role, source in files:
        kind = kinds[role]
        url = upload(origin, key, model, source, kind)
        if frames:
            obj[role + "_image"] = url
        else:
            field = kind + "_url"
            obj["content"].append({"type": field, "role": role, field: {"url": url}})
