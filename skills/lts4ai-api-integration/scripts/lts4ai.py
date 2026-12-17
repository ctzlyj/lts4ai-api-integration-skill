#!/usr/bin/env python3
"""Live LTS4AI catalog and single-request client (Python 3.10+, standard library)."""

import argparse
import base64
import binascii
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from uuid import uuid4

import lts4ai_video
import lts4ai_auth
from check_lts4ai import DEFAULT_BASE_URL, NoRedirect, model_records, request_json, service_origin


ROUTES = {
    "openai": "/v1/chat/completions",
    "openai-response": "/v1/responses",
    "anthropic": "/v1/messages",
    "gemini": "/v1beta/models/{model}:generateContent",
    "image-generation": "/v1/images/generations",
    "image-edit": "/v1/images/edits",
    "openai-video": lts4ai_video.ROOT,
    "embeddings": "/v1/embeddings",
    "speech": "/v1/audio/speech",
    "transcription": "/v1/audio/transcriptions",
    "translation": "/v1/audio/translations",
}
IMAGE_ROUTES = {"image-generation", "image-edit"}
SPECIALIZED_ROUTES = IMAGE_ROUTES | {"embeddings", "speech", "transcription", "translation", "jina-rerank", "openai-video"}
CLIENT_ENDPOINT = {"codex": "openai-response", "claude-code": "anthropic", "chat-completions": "openai"}
CANDIDATE_STATUSES = {"candidate", "public_preview"}
FABLE_ALIASES = {
    "claude-fable-5", "claude-fable-5--max", "claude-fable-5-1", "claude-fable-5-1--max",
    "claude-fable-5-2", "claude-fable-5-2--max", "claude-fable-5-2--standard",
}
# Both sets passed the local Codex fixture. Supplier visibility records the exact route on 2026-12-04.
CLAUDE_CATALOG_VISIBLE_20261204 = {
    "claude-fable-5--max", "claude-fable-5-1--max",
    "claude-fable-5-2--max", "claude-fable-5-2--standard",
    "claude-haiku-4-5--max", "claude-haiku-5-5",
    "claude-opus-4-6--max", "claude-opus-4-6--standard",
    "claude-opus-4-7--max", "claude-opus-4-7--standard",
    "claude-opus-4-8--max", "claude-opus-4-8--standard",
    "claude-opus-5--max", "claude-opus-5--standard",
    "claude-opus-5-5--max", "claude-opus-5-5--standard",
    "claude-sonnet-4-6--max", "claude-sonnet-4-6--standard",
    "claude-sonnet-5--max", "claude-sonnet-5--standard",
    "claude-sonnet-5-5--max", "claude-sonnet-5-5--standard",
}
CLAUDE_GROUP_REFUSED_20261204 = {
    "claude-fable-5", "claude-fable-5-1",
    "claude-fable-5-2", "claude-haiku-4-5",
    "claude-haiku-4-5-20251001", "claude-opus-4-5",
    "claude-opus-4-5-20251101", "claude-opus-4-6",
    "claude-opus-4-7", "claude-opus-4-8",
    "claude-opus-5", "claude-opus-5-5",
    "claude-sonnet-4-5", "claude-sonnet-4-5-20250929",
    "claude-sonnet-4-6", "claude-sonnet-5",
    "claude-sonnet-5-5",
}
GEMINI_CODEX_CHECKS = {
    "gemini-3.8-flash": "Two live supplier turns returned the tool marker; Codex accepted the recorded final stream on replay.",
    "gemini-4-argon": "Codex CLI completed two live supplier turns and returned the tool marker.",
    "gemini-4-carbon": "Simulated Gemini tool roundtrip passed. The live supplier returned HTTP 429 before a tool call.",
    "gemini-4-hydrogen": "Two live supplier turns passed. Codex resumed the recorded first stream and returned the tool marker.",
    "gemini-4-neon": "Simulated Gemini tool roundtrip passed. The live supplier logged HTTP 429 then 504 for the same request.",
}
MULTIPART_ROUTES = {"image-edit", "transcription", "translation"}
REQUEST_LIMIT = 50 * 1024 * 1024
PRICING_FIELDS = (
    "quota_type", "model_price", "model_ratio", "completion_ratio",
    "billing_mode", "billing_expr", "image_request_billing", "max_images_per_request",
)


def endpoints_for(model, row, advertised_routes):
    endpoints = {}
    for endpoint in row.get("supported_endpoint_types") or []:
        route = advertised_routes.get(endpoint, {})
        path = ROUTES.get(endpoint)
        if path is None and isinstance(route, dict) and route.get("method") == "POST":
            candidate = route.get("path", "")
            if isinstance(candidate, str) and re.fullmatch(r"/v1/[\w-]+(?:/[\w-]+)*", candidate):
                path = candidate
        if path:
            endpoints[endpoint] = path

    # Production generic-channel inference omits the GPT 2.5 Images routes
    # and adds a Chat route that the dedicated GPT 2.6 router rejects.
    if model in {"gpt-image-2.5", "gpt-image-2.6", "GPT-image-2"}:
        endpoints.update({name: ROUTES[name] for name in IMAGE_ROUTES})
    if model == "gpt-image-2.6":
        endpoints.pop("openai", None)
    return dict(sorted(endpoints.items()))


def catalog(origin, key):
    pricing = request_json(origin + "/api/pricing", None, 20)
    if not isinstance(pricing, dict) or pricing.get("success") is not True or not isinstance(pricing.get("data"), list):
        raise ValueError("Model Square returned an unexpected response")
    routes = pricing.get("supported_endpoint", {})
    entries = {row["model_name"]: row for row in pricing["data"] if isinstance(row, dict) and isinstance(row.get("model_name"), str)}
    token_records = {}
    if key:
        token_records = {item["id"]: item for item in model_records(request_json(origin + "/v1/models", key, 20))}
    ids = token_records.keys() if key else entries.keys()
    result = []
    for name in sorted(ids):
        row = entries.get(name, {})
        endpoints = endpoints_for(name, row, routes)
        is_image = row.get("image_request_billing") == "submitted_attempt" or bool(IMAGE_ROUTES & endpoints.keys())
        capabilities = ["image"] if is_image else []
        if "openai-video" in endpoints:
            capabilities.append("video")
        elif not is_image and {"openai", "openai-response", "anthropic", "gemini"} & endpoints.keys():
            capabilities.append("text")
        if "embeddings" in endpoints:
            capabilities.append("embedding")
        if {"speech", "transcription", "translation"} & endpoints.keys():
            capabilities.append("audio")
        result.append({
            "id": name, "available": True if key else None, "capabilities": capabilities,
            "endpoints": endpoints, "advertised_endpoint_types": row.get("supported_endpoint_types", []),
            "token_endpoint_types": token_records.get(name, {}).get("supported_endpoint_types"),
            "tags": row.get("tags", ""),
            "groups": row.get("enable_groups", []), "description": row.get("description", ""),
            "pricing": {field: row[field] for field in PRICING_FIELDS if field in row},
        })
    return result


def add_video_offers(origin, entries):
    """Attach public video tiers only to the already filtered model IDs."""
    try:
        data = request_json(origin + "/v1/videos/catalog", None, 20)
        models = data.get("models", {}) if isinstance(data, dict) else {}
    except (OSError, ValueError, urllib.error.HTTPError):
        models = {}
    for entry in entries:
        offer = models.get(entry["id"]) if isinstance(models, dict) else None
        entry["video"] = None
        entry["pricing"] = None
        if not isinstance(offer, dict) or offer.get("billing") not in ("per_request", "per_second"):
            continue
        tiers = offer.get("tiers")
        if isinstance(tiers, list) and tiers and all(isinstance(t, dict) for t in tiers):
            fields = ("resolution", "min_seconds", "max_seconds", "available")
            entry["pricing"] = {"currency": "CNY", "billing": offer["billing"]}
            entry["video"] = {
                "billing": offer["billing"],
                "default_resolution": offer.get("default_resolution"),
                "tiers": [{**{k: t.get(k) for k in fields}, **lts4ai_video.money(t)} for t in tiers],
            }


def coding_check(entry, model, client, origin, authenticated):
    endpoint = CLIENT_ENDPOINT[client]
    public_types = entry["advertised_endpoint_types"] if entry else []
    token_types = entry["token_endpoint_types"] if entry else None
    result = {
        "model": model, "client": client, "required_endpoint": ROUTES[endpoint],
        "access": "unverified", "advertised_endpoint_types": public_types,
        "token_endpoint_types": token_types, "protocol_evidence": "not_listed",
        "tool_roundtrip": "unverified",
    }
    if authenticated:
        result["access"] = "visible" if entry else "not_visible"
    if entry is None:
        result["status"] = "model_not_visible" if authenticated else "not_in_public_catalog"
        return result

    official = origin == service_origin(DEFAULT_BASE_URL)
    is_fable = official and model in FABLE_ALIASES
    if official and client == "codex" and model == "gpt-6.1-sol":
        result["historical_evidence"] = "2026-12-01: ordinary Responses stream completed on LTS4AI"
    if official and client == "codex" and (model in CLAUDE_CATALOG_VISIBLE_20261204 or model in CLAUDE_GROUP_REFUSED_20261204):
        result["tool_roundtrip"] = "2026-12-04: Codex CLI and released gateway code with local simulated Claude Messages"
        if model in CLAUDE_CATALOG_VISIBLE_20261204:
            result["last_supplier_check"] = "2026-12-04 09:10 +08:00: exact target visible to its configured supplier credential (catalog GET only)."
        else:
            result["last_supplier_check"] = "2026-12-04 09:12 +08:00: supplier denied group access (403) on this route; live inference availability unconfirmed."
    if is_fable and client == "codex":
        result["historical_evidence"] = "2026-12-03: Fable alias included in gateway Responses release"
        if model == "claude-fable-5-2":
            result["tool_roundtrip"] = "2026-12-03: Codex CLI and production gateway with simulated upstream"
    if official and client == "codex" and model in GEMINI_CODEX_CHECKS:
        result["tool_roundtrip"] = "2026-12-04: " + GEMINI_CODEX_CHECKS[model]

    declared = isinstance(public_types, list) and endpoint in public_types
    if declared:
        result["protocol_evidence"] = "public_catalog"
    if token_types is not None:
        if not isinstance(token_types, list) or (endpoint in token_types) != declared:
            result["protocol_evidence"] = "catalogs_disagree_or_incomplete"
        elif declared:
            result["protocol_evidence"] = "public_and_token_catalogs"

    capabilities = set(entry["capabilities"])
    endpoint_lists = [types for types in (public_types, token_types) if isinstance(types, list)]
    specialized = any(route in types for types in endpoint_lists for route in SPECIALIZED_ROUTES)
    if "video" in capabilities and declared:
        result["status"] = "primary_text_model_unconfirmed"
    elif capabilities and "text" not in capabilities:
        result["status"] = "non_text_model"
    elif specialized:
        result["status"] = "primary_text_model_unconfirmed"
    elif not public_types or not capabilities:
        result["status"] = "metadata_missing"
    elif result["protocol_evidence"] == "catalogs_disagree_or_incomplete":
        result["status"] = "metadata_conflict"
    elif not declared:
        result["status"] = "historical_only" if "historical_evidence" in result else "endpoint_not_listed"
    elif client == "claude-code" and not matches_family(entry, "claude", origin):
        result["status"] = "claude_family_unconfirmed"
    else:
        result["status"] = "candidate" if authenticated else "public_preview"
    return result


def coding_candidates(entries, client, origin, authenticated, family=None):
    models = []
    for entry in entries:
        if family and not matches_family(entry, family, origin):
            continue
        result = coding_check(entry, entry["id"], client, origin, authenticated)
        if result["status"] in CANDIDATE_STATUSES:
            candidate = {"id": entry["id"], "protocol_evidence": result["protocol_evidence"],
                         "tool_roundtrip": result["tool_roundtrip"]}
            if "last_supplier_check" in result:
                candidate["last_supplier_check"] = result["last_supplier_check"]
            models.append(candidate)
    return {"client": client, "access": "visible" if authenticated else "unverified", "models": models}


def matches_family(entry, family, origin):
    if family == "claude" and origin == service_origin(DEFAULT_BASE_URL) and entry["id"] in FABLE_ALIASES:
        return True
    tags = entry["tags"]
    if isinstance(tags, str):
        tags = tags.split(",")
    return isinstance(tags, list) and any(isinstance(tag, str) and tag.strip().lower() == family for tag in tags)


def payload_for(path, model, values, is_image):
    if not isinstance(values, dict):
        raise ValueError("Payload must be a JSON object")
    if "model" in values and values["model"] != model:
        raise ValueError("Payload model differs from the selected model")
    body = {**values, "model": model}
    if "{model}" in path:
        path = path.replace("{model}", urllib.parse.quote(model, safe=""))
        body.pop("model")
    if is_image:
        if "n" in body and (type(body["n"]) is not int or body["n"] != 1):
            raise ValueError("Image requests must use n=1")
        if path in IMAGE_ROUTES_PATHS:
            if body.get("stream") is True:
                raise ValueError("This client expects a single JSON image result")
            body["n"] = 1
    return path, body


IMAGE_ROUTES_PATHS = {ROUTES[name] for name in IMAGE_ROUTES}


def multipart(values, files):
    boundary = uuid4().hex
    parts = []
    size = 0
    for name, value in values.items():
        if not re.fullmatch(r"[A-Za-z0-9_.\[\]-]+", name) or isinstance(value, (dict, list)):
            raise ValueError("Multipart JSON fields must be named scalar fields")
        content = value if isinstance(value, str) else json.dumps(value)
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{content}\r\n'.encode())
    for spec in files:
        field, sep, filename = spec.partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_.\[\]-]+", field):
            raise ValueError("Use --file FIELD=PATH")
        source = Path(filename)
        mime = mimetypes.guess_type(source.name)[0] or "application/octet-stream"
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", source.name)
        with source.open("rb") as stream:
            chunk = stream.read(REQUEST_LIMIT - size + 1)
        size += len(chunk)
        if size > REQUEST_LIMIT:
            raise ValueError("Multipart files exceed 50 MiB")
        parts.extend([
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{safe_name}"\r\nContent-Type: {mime}\r\n\r\n'.encode(),
            chunk, b"\r\n",
        ])
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), "multipart/form-data; boundary=" + boundary


def image_from_json(data):
    if not isinstance(data, dict):
        raise ValueError("Image reply is not an object")
    for image in data.get("data") or []:
        if isinstance(image, dict) and isinstance(image.get("b64_json"), str) and image["b64_json"]:
            return base64.b64decode(image["b64_json"], validate=True)
    for candidate in data.get("candidates") or []:
        for item in candidate.get("content", {}).get("parts", []):
            inline = item.get("inlineData") or item.get("inline_data") or {}
            if inline.get("data") and str(inline.get("mimeType", inline.get("mime_type", ""))).startswith("image/"):
                return base64.b64decode(inline["data"], validate=True)
    for choice in data.get("choices") or []:
        message = choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            match = re.search(r"data:image/[A-Za-z0-9.+-]+;base64,([A-Za-z0-9+/=]+)", content)
            if match:
                return base64.b64decode(match[1], validate=True)
        for part in (content if isinstance(content, list) else []) + (message.get("images") or []):
            url = part.get("image_url") if isinstance(part, dict) else None
            url = url.get("url") if isinstance(url, dict) else url
            if isinstance(url, str) and re.fullmatch(r"data:image/[A-Za-z0-9.+-]+;base64,[A-Za-z0-9+/=]+", url):
                return base64.b64decode(url.split(",", 1)[1], validate=True)
    return None


def invoke(args, origin, key, entries):
    selected = next((entry for entry in entries if entry["id"] == args.model), None)
    if not selected or args.endpoint not in selected["endpoints"]:
        raise ValueError("This exact model and endpoint pair is unavailable to the configured key")
    if args.endpoint == "openai-video":
        if args.file or args.save_image or args.timeout is not None:
            raise ValueError("请使用 video 子命令和 JSON 参数，视频下载使用原任务号")
        args.action = "submit"
        return lts4ai_video.run(args, origin, key, entries)
    if selected["endpoints"][args.endpoint].startswith(("/v1/videos", "/v1/video/")):
        raise ValueError("请通过 openai-video 端点提交视频任务")
    if args.order or args.max_points is not None or args.max_cny is not None or args.confirm_quote:
        raise ValueError("订单和金额上限仅适用于 openai-video")
    is_image = "image" in selected["capabilities"]
    source = sys.stdin if args.payload == "-" else Path(args.payload)
    values = json.load(source) if source is sys.stdin else json.loads(source.read_text(encoding="utf-8"))
    path, values = payload_for(selected["endpoints"][args.endpoint], args.model, values, is_image)
    if args.file and args.endpoint not in MULTIPART_ROUTES:
        raise ValueError("Use --file with image-edit, transcription, or translation")
    if args.endpoint in MULTIPART_ROUTES and not args.file:
        raise ValueError("This endpoint requires a --file FIELD=PATH attachment")
    if args.save_image and not is_image:
        raise ValueError("--save-image requires an image model")
    for output in (args.output, args.save_image):
        if output and (output.exists() or not output.parent.is_dir()):
            raise ValueError("Output must be a new file in an existing directory")
    if args.output and args.save_image and args.output.resolve() == args.save_image.resolve():
        raise ValueError("Raw response and decoded image require separate paths")
    body, mime = multipart(values, args.file) if args.file else (json.dumps(values).encode(), "application/json")
    if len(body) > REQUEST_LIMIT:
        raise ValueError("Request exceeds 50 MiB")
    timeout = args.timeout if args.timeout is not None else (570 if is_image else 120)
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Timeout must be finite and positive")
    if not args.execute:
        print(json.dumps({"method": "POST", "path": path, "model": args.model, "timeout_seconds": timeout,
                          "pricing": selected["pricing"], "request_sent": False}, ensure_ascii=True))
        return 0
    req = urllib.request.Request(origin + path, body, method="POST", headers={
        "Authorization": "Bearer " + key, "Content-Type": mime,
        "Accept": "text/event-stream" if values.get("stream") is True else "*/*",
    })
    # Inference uses exactly one request. Do not follow redirects or retry it.
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout) as response:
        rid = response.headers.get("x-oneapi-request-id") or response.headers.get("x-request-id")
        print("HTTP " + str(response.status) + safe_request_id(rid), file=sys.stderr)
        if args.save_image:
            raw = response.read(64 * 1024 * 1024 + 1)
            if len(raw) > 64 * 1024 * 1024:
                raise ValueError("Image response exceeds 64 MiB")
            if args.output:
                with args.output.open("xb") as out:
                    out.write(raw)
            image = image_from_json(json.loads(raw))
            if image is None:
                if not args.output:
                    sys.stdout.buffer.write(raw)
                raise ValueError("No inline image found. Check the original response for a result URL or other format")
            with args.save_image.open("xb") as out:
                out.write(image)
        elif args.output:
            with args.output.open("xb") as out:
                shutil.copyfileobj(response, out)
        elif response.headers.get_content_type() == "text/event-stream":
            for line in response:
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
        else:
            shutil.copyfileobj(response, sys.stdout.buffer)
    return 0


def safe_request_id(value):
    return " request ID " + value if value and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) else ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="LTS4AI Skill 2026.12.17.1")
    parser.add_argument("--connect", action="store_true", help="未连接时在本机打开授权页，完成后继续原任务")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("catalog", help="List Model Square entries and current token access")
    listing.add_argument("--kind", choices=("image", "text", "embedding", "audio", "video"))
    listing.add_argument("--model", help="Exact model ID")
    check = commands.add_parser("coding-check", help="Check primary models for a client using read-only catalogs")
    check.add_argument("--client", required=True, choices=CLIENT_ENDPOINT)
    check.add_argument("--family", help="Filter --list by exact catalog tag, for example claude")
    selection = check.add_mutually_exclusive_group(required=True)
    selection.add_argument("--model", help="Exact model ID")
    selection.add_argument("--list", action="store_true", help="List current protocol candidates for this client")
    call = commands.add_parser("call", help="Validate a request, or send once with --execute")
    call.add_argument("--model", required=True)
    call.add_argument("--endpoint", required=True, help="Endpoint name shown in catalog")
    call.add_argument("--payload", required=True, help="JSON file, or - to read JSON from stdin")
    call.add_argument("--file", action="append", default=[], help="Multipart attachment FIELD=PATH (repeatable)")
    call.add_argument("--output", type=Path, help="New file for the raw response")
    call.add_argument("--save-image", type=Path, help="New file for decoded original image bytes")
    call.add_argument("--timeout", type=float)
    call.add_argument("--execute", action="store_true", help="Send one potentially billable inference request")
    call.add_argument("--order", help="openai-video 业务订单号")
    call.add_argument("--max-points", type=float, help=argparse.SUPPRESS)
    call.add_argument("--confirm-quote", help="视频免费核价后取得的 quote_id")
    call.add_argument("--max-cny", help="本次视频最高人民币金额")
    lts4ai_auth.register(commands)
    lts4ai_video.register(commands)
    args = parser.parse_args()
    if args.command == "coding-check" and args.family is not None:
        args.family = args.family.strip().lower()
        if not args.list or not args.family:
            parser.error("--family requires --list and a nonempty catalog tag")
    base = os.environ.get("LTS4AI_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    try:
        origin = service_origin(base)
        if base not in {origin, origin + "/v1"}:
            raise ValueError("LTS4AI_BASE_URL must be the service origin or end in /v1")
        if args.command == "auth":
            return lts4ai_auth.run(args, origin)
        key = lts4ai_auth.read_key(origin)
        had_key = bool(key)
        if not key and args.connect:
            if origin != lts4ai_auth.ORIGIN:
                raise ValueError("自动连接仅适用于 LTS4AI 正式站")
            key, _, _ = lts4ai_auth.connect(getattr(args, "model", None), session_ok=True)
        if args.command == "video" and args.action in ("status", "download"):
            return lts4ai_video.run(args, origin, key)
        if args.command in ("call", "video") and not key:
            raise ValueError(lts4ai_auth.HELP)
        try:
            entries = catalog(origin, key)
        except urllib.error.HTTPError as denied:
            # Only repeat a read-only catalog request; never replay an operation.
            if (denied.code != 401 or not args.connect or not key or origin != lts4ai_auth.ORIGIN
                    or args.command not in ("call", "video", "coding-check")):
                raise
            key, _, _ = lts4ai_auth.connect(getattr(args, "model", None), session_ok=True)
            entries = catalog(origin, key)
            had_key = False
        if (args.command == "video" and args.action == "quote" and args.connect and had_key
                and origin == lts4ai_auth.ORIGIN and not any(row["id"] == args.model for row in entries)):
            # A previously saved, model-specific key may not cover this request.
            public = catalog(origin, None)
            if any(row["id"] == args.model and "video" in row["capabilities"] for row in public):
                key, _, _ = lts4ai_auth.connect(args.model, session_ok=True)
                entries = catalog(origin, key)
        if args.command == "video":
            return lts4ai_video.run(args, origin, key, entries)
        if args.command == "coding-check":
            if args.list:
                print(json.dumps(coding_candidates(entries, args.client, origin, bool(key), args.family), ensure_ascii=True, indent=2))
                return 0
            entry = next((row for row in entries if row["id"] == args.model), None)
            result = coding_check(entry, args.model, args.client, origin, bool(key))
            print(json.dumps(result, ensure_ascii=True, indent=2))
            return 0 if result["status"] in CANDIDATE_STATUSES else 3
        if args.command == "call":
            return invoke(args, origin, key, entries)
        entries = [row for row in entries if (not args.kind or args.kind in row["capabilities"])
                   and (not args.model or row["id"] == args.model)]
        videos = [item for item in entries if "video" in item["capabilities"]]
        if videos:
            add_video_offers(origin, videos)
        print(json.dumps({"source": "authenticated" if key else "public", "models": entries}, ensure_ascii=True, indent=2))
        return 0 if entries or not args.model else 3
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            print("授权失效或当前 Key 没有权限，请使用 auth login 重新连接。不要自动重发付费任务。", file=sys.stderr)
        print("HTTP " + str(error.code) + safe_request_id(error.headers.get("x-oneapi-request-id") or
              error.headers.get("x-request-id")), file=sys.stderr)
    except (json.JSONDecodeError, binascii.Error, UnicodeError, OSError, TypeError, KeyError, AttributeError):
        print("LTS4AI request or file processing failed. Check input and original request status.", file=sys.stderr)
    except ValueError as error:
        print(str(error), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
