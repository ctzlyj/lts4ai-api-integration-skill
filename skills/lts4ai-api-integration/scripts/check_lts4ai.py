#!/usr/bin/env python3
"""Read-only LTS4AI health and model availability checker."""

from __future__ import annotations

import argparse
import lts4ai_auth
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


DEFAULT_BASE_URL = "https://api.lts4ai.com/v1"


def normalize_base_url(value: str) -> str:
    return value.rstrip("/")


def service_origin(base_url: str) -> str:
    parsed = urllib.parse.urlsplit(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("LTS4AI_BASE_URL must be an absolute HTTP(S) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Base URL must not contain credentials, query parameters or fragments")
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Remote API endpoints require HTTPS")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A redirect must not forward the application's bearer credential.
        return None


def request_json(url: str, api_key: str | None, timeout: float) -> object:
    headers = {"Accept": "application/json", "User-Agent": "lts4ai-skill-check/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        return json.load(response)


def model_records(payload: object) -> list[dict]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("unexpected /v1/models response shape")
    return [item for item in payload["data"] if isinstance(item, dict) and isinstance(item.get("id"), str)]


def model_ids(payload: object) -> list[str]:
    return [item["id"] for item in model_records(payload)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check LTS4AI health and optionally validate an exact model ID. No inference is sent."
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("LTS4AI_BASE_URL", DEFAULT_BASE_URL),
        help="OpenAI-compatible Base URL (default: LTS4AI_BASE_URL or production)",
    )
    parser.add_argument("--model", help="Exact model ID to validate through GET /v1/models")
    parser.add_argument("--list", action="store_true", help="Print available model IDs")
    parser.add_argument("--pricing", action="store_true", help="Print live public pricing for the selected model or catalog; sends no inference")
    parser.add_argument("--timeout", type=float, default=15.0, help="Request timeout in seconds")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        base_url = normalize_base_url(args.base_url)
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            raise ValueError("Timeout must be positive and finite")
        status = request_json(f"{service_origin(base_url)}/api/status", None, args.timeout)
        healthy = isinstance(status, dict) and status.get("success") is True
        if not healthy:
            print("LTS4AI public status returned an unexpected response", file=sys.stderr)
            return 1
        print("LTS4AI public status: healthy")

        if args.pricing:
            pricing = request_json(f"{service_origin(base_url)}/api/pricing", None, args.timeout)
            if not isinstance(pricing, dict) or pricing.get("success") is not True or not isinstance(pricing.get("data"), list):
                raise ValueError("unexpected /api/pricing response shape")
            fields = ("model_name", "quota_type", "billing_mode", "billing_expr", "model_price", "model_ratio", "completion_ratio", "enable_groups", "supported_endpoint_types", "image_request_billing", "max_images_per_request")
            selected = [row for row in pricing["data"] if isinstance(row, dict) and (not args.model or row.get("model_name") == args.model)]
            public = [{key: row[key] for key in fields if key in row} for row in selected]
            videos = [{"id": row["model_name"]} for row in public
                      if "openai-video" in (row.get("supported_endpoint_types") or [])]
            if videos:
                from lts4ai import add_video_offers
                add_video_offers(service_origin(base_url), videos)
                video_map = {v["id"]: v["video"] for v in videos}
                for row in public:
                    if row["model_name"] in video_map:
                        name = row["model_name"]
                        row.clear()
                        row.update(model_name=name, video=video_map[name])
            print(json.dumps({"public_pricing": public}, ensure_ascii=True))

        api_key = lts4ai_auth.read_key(service_origin(base_url))
        if not api_key:
            if args.model or args.list:
                print(lts4ai_auth.HELP, file=sys.stderr)
                return 2
            print("尚未连接账号，已完成公开检查")
            return 0

        models = model_ids(request_json(f"{base_url}/models", api_key, args.timeout))
        print(f"Authenticated model check: {len(models)} models available")
        if args.list:
            for model in sorted(models):
                print(model)
        if args.model:
            if args.model not in models:
                print(f"Selected model is unavailable: {args.model}", file=sys.stderr)
                return 3
            print(f"Selected model is available: {args.model}")
        return 0
    except urllib.error.HTTPError as error:
        print(f"LTS4AI check failed with HTTP {error.code}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
        print(f"LTS4AI check failed ({type(error).__name__}); check URL, network and response format", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
