import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import lts4ai
import lts4ai_video


def make_fake_mp4(mdat_size: int = 2048) -> bytes:
    ftyp = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isommp41"
    moov = b"\x00\x00\x00\x10moov" + b"\x00" * 8
    mdat_payload = b"\x00" * mdat_size
    mdat = (len(mdat_payload) + 8).to_bytes(4, "big") + b"mdat" + mdat_payload
    return ftyp + moov + mdat


class FakeResponse(io.BytesIO):
    def __init__(
        self,
        body: bytes,
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(body)
        self.status = status
        self.headers = Message()
        if headers:
            for key, value in headers.items():
                self.headers[key] = value


class TestSaveMp4(unittest.TestCase):
    def test_full_file_and_no_overwrite(self):
        data = make_fake_mp4()
        for length in (None, str(len(data))):
            headers = {"Content-Type": "video/mp4"}
            if length:
                headers["Content-Length"] = length
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "clip.mp4"
                lts4ai_video.save_mp4(FakeResponse(data, headers=headers), output)
                self.assertEqual(output.read_bytes(), data)
                with self.assertRaises((ValueError, OSError)):
                    lts4ai_video.save_mp4(FakeResponse(make_fake_mp4(2500), headers=headers), output)
                self.assertEqual(output.read_bytes(), data)

    def test_incomplete_or_invalid_video_leaves_no_partial_files(self):
        data = make_fake_mp4()
        mp4 = {"Content-Type": "video/mp4"}
        for response in [
            FakeResponse(data, 206, mp4), FakeResponse(data, 502, mp4),
            FakeResponse(data, 200, {"Content-Type": "text/html"}),
            FakeResponse(b"bad" * 1024, 200, mp4),
            FakeResponse(data[:-128], 200, mp4),
            FakeResponse(data[:-128], 200, {**mp4, "Content-Length": str(len(data))}),
            FakeResponse(data, 200, {**mp4, "Content-Length": str(len(data) - 64)}),
            FakeResponse(data, 200, {**mp4, "Content-Range": "bytes 0-30/4000"}),
        ]:
            with self.subTest(headers=response.headers), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises((ValueError, OSError)):
                    lts4ai_video.save_mp4(response, Path(tmp) / "clip.mp4")
                self.assertEqual(list(Path(tmp).iterdir()), [])


MODEL = "test-model-per-call"
TASK = "vid_" + "b" * 32
ROOT = "/v1/videos"
CREATE = ["--model", MODEL, "--payload", "-"]
EXECUTE = ["--execute", "--order", "order-42"]
PAYLOAD = {"prompt": "示例镜头", "seconds": 5, "ratio": "9:16"}


class VideoTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.video_types = ["openai-video"]
        self.quote = dict(model=MODEL, points=8.25, seconds=5, resolution="768p", ratio="9:16",
                          billing="per_request")
        self.job = dict(id=TASK, model=MODEL, status="queued", billing_status="held", progress=0,
                        points=8.25, url="https://private.invalid/secret")
        self.submit_code = 200
        self.content_code = 200
        owner = self

        class API(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, data, code=200):
                raw = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", "video/mp4" if isinstance(data, bytes) else "application/json")
                self.send_header("Content-Length", str(len(raw)))
                if code == 302:
                    self.send_header("Location", "/leaked")
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                owner.requests.append((self.path, self.headers, None))
                if self.path == "/api/pricing":
                    rows = [{"model_name": m, "supported_endpoint_types": ["openai-video"]}
                            for m in [MODEL, "not-granted"]]
                    self.reply({"success": True, "data": rows})
                elif self.path == ROOT + "/catalog":
                    offer = dict(billing="per_request", default_resolution="768p",
                                 tiers=[dict(resolution="768p", min_seconds=1, max_seconds=15,
                                             points=8.25, available=True, extra="private.invalid")])
                    self.reply({"models": {MODEL: offer, "not-granted": offer}})
                elif self.path == "/v1/models":
                    self.reply({"data": [{"id": MODEL, "supported_endpoint_types": owner.video_types}]})
                elif self.path == ROOT + "/" + TASK:
                    self.reply(owner.job)
                elif self.path == ROOT + "/" + TASK + "/content":
                    self.reply(make_fake_mp4(), owner.content_code)
                else:
                    self.reply({}, 404)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                owner.requests.append((self.path, self.headers, body))
                if self.path == ROOT + "/quote":
                    self.reply(owner.quote)
                elif self.path == ROOT:
                    self.reply(owner.job, owner.submit_code)
                else:
                    self.reply({}, 404)

        server = HTTPServer(("127.0.0.1", 0), API)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}/v1"
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = Path(self.tmp.name) / "clip.mp4"

    def cli(self, *args, payload=PAYLOAD, key="fixture-key", code=0):
        self.requests.clear()
        env = {"LTS4AI_API_KEY": key, "LTS4AI_BASE_URL": self.base, "NO_PROXY": "127.0.0.1"}
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        with patch.dict(os.environ, env), patch.object(sys, "argv", ["lts4ai.py", *args]), \
                patch.object(sys, "stdin", io.StringIO(raw)), \
                redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
            result = lts4ai.main()
        output = stdout.getvalue() + stderr.getvalue()
        for sensitive in ("fixture-key", "private.invalid", "示例镜头"):
            self.assertNotIn(sensitive, output)
        self.assertEqual(result, code, output)
        for path, headers, _ in self.requests:
            self.assertEqual(headers.get("Authorization"), None if path in ("/api/pricing", ROOT + "/catalog") else "Bearer " + key)
        return json.loads(stdout.getvalue()) if stdout.getvalue() else None

    def paths(self):
        return [r[0] for r in self.requests]

    def test_video_discovery_and_coding_exclusion(self):
        self.assertEqual(len(self.cli("catalog", "--kind", "video", key="")["models"]), 2)
        models = self.cli("catalog", "--kind", "video")["models"]
        self.assertEqual([m["id"] for m in models], [MODEL])
        self.assertEqual(models[0]["video"]["billing"], "per_request")
        self.assertEqual(models[0]["video"]["tiers"][0]["max_seconds"], 15)
        self.assertNotIn("extra", models[0]["video"]["tiers"][0])
        self.assertEqual(models[0]["endpoints"], {"openai-video": ROOT})
        self.assertEqual(self.cli("catalog", "--kind", "text")["models"], [])
        self.assertEqual(self.cli("coding-check", "--client", "codex", "--list")["models"], [])

    def test_no_generation_without_execute(self):
        for args in (["video", "quote"], ["video", "submit"], ["call", "--endpoint", "openai-video"]):
            result = self.cli(*args, *CREATE)
            self.assertFalse(result["generation_sent"])
            self.assertEqual(result["quote"]["currency"], "CNY")
            self.assertAlmostEqual(result["quote"]["amount_cny"], 8.25 / 45)
            self.assertNotIn("points", result["quote"])
            self.assertEqual(self.paths(), ["/api/pricing", "/v1/models", ROOT + "/quote"])

    def test_15s_product_photo_and_confirmed_budget(self):
        override = patch(__name__ + ".MODEL", "minimax-h3-15s")
        override.start()
        self.addCleanup(override.stop)
        CREATE = ["--model", MODEL, "--payload", "-"]
        self.quote.update(currency="CNY", amount_cny=1.26, points=56.7, seconds=15, billing="per_request", model=MODEL)
        self.job.update(currency="CNY", amount_cny=1.26, points=56.7, model=MODEL)
        photo = Path(self.tmp.name) / "主图1.jpg"
        photo.write_bytes(b"fixture")
        payload = {**PAYLOAD, "seconds": 15}
        with patch("lts4ai_assets.upload", return_value="https://example.org/asset.jpg") as upload:
            q = self.cli("video", "quote", *CREATE, "--image", str(photo), payload=payload)["quote"]
            self.assertEqual(q["materials"]["first_frame"], 0)
            self.assertEqual(q["materials"]["images"], 1)
            self.assertEqual(q["amount_cny"], 1.26)
            self.assertNotIn("points", q)
            self.assertEqual(json.loads(self.requests[-1][2])["content"][1]["image_url"]["url"], "https://example.org/asset.jpg")
            self.assertNotIn(ROOT, self.paths())
            self.cli("video", "submit", *CREATE, *EXECUTE, "--image", str(photo),
                     "--max-cny", "1.25", "--confirm-quote", q["quote_id"], payload=payload, code=1)
            self.assertNotIn(ROOT, self.paths())
            self.cli("video", "submit", *CREATE, *EXECUTE, "--max-cny", "1.26",
                     "--confirm-quote", q["quote_id"], payload=payload, code=1)
            self.assertNotIn(ROOT, self.paths())
            result = self.cli("video", "submit", *CREATE, *EXECUTE, "--image", str(photo),
                              "--max-cny", "1.26", "--confirm-quote", q["quote_id"], payload=payload)
            self.assertEqual(result["amount_cny"], 1.26)
            self.assertEqual(self.paths().count(ROOT), 1)
            self.assertEqual(upload.call_count, 3)

    def test_quote_change_invalidates_consent_even_with_budget(self):
        self.quote.update(currency="CNY", amount_cny=4.94, points=222.3)
        old = self.cli("video", "quote", *CREATE)["quote"]
        self.quote.update(amount_cny=5.32, points=239.4)
        self.cli("video", "submit", *CREATE, *EXECUTE, "--max-cny", "6.00",
                 "--confirm-quote", old["quote_id"], code=1)
        self.assertNotIn(ROOT, self.paths())

    def test_no_conversion_to_text_when_upload_fails(self):
        override = patch(__name__ + ".MODEL", "minimax-h3-15s")
        override.start()
        self.addCleanup(override.stop)
        CREATE = ["--model", MODEL, "--payload", "-"]
        photo = Path(self.tmp.name) / "photo.jpg"
        photo.write_bytes(b"fixture")
        with patch("lts4ai_assets.upload", side_effect=ValueError("upload failed")):
            self.cli("video", "submit", *CREATE, *EXECUTE, "--image", str(photo),
                     "--max-cny", "1.95", "--confirm-quote", "0" * 64, code=1)
        self.assertNotIn(ROOT, self.paths())
        self.assertNotIn(ROOT + "/quote", self.paths())

    def test_desktop_submit_requires_bound_quote(self):
        for extra in ([], ["--max-cny", "5"], ["--confirm-quote", "a" * 64]):
            self.cli("--connect", "video", "submit", *CREATE, *EXECUTE, *extra, code=1)
            self.assertNotIn(ROOT, self.paths())
            self.assertNotIn(ROOT + "/quote", self.paths())

    def test_public_and_authenticated_catalog_have_only_yuan_for_video(self):
        for key in ("", "fixture-key"):
            model = self.cli("catalog", "--model", MODEL, key=key)["models"][0]
            self.assertEqual(model["pricing"], {"billing": "per_request", "currency": "CNY"})
            self.assertEqual(model["video"]["tiers"][0]["currency"], "CNY")
            self.assertNotIn("points", model["video"]["tiers"][0])

    def test_extended_ratio_and_yuan_only(self):
        self.quote.update(ratio="adaptive", amount_cny=1.95, currency="CNY")
        self.quote.pop("points")
        result = self.cli("video", "quote", *CREATE, payload={**PAYLOAD, "ratio": "adaptive"})
        self.assertEqual(result["quote"]["amount_cny"], 1.95)

    def test_one_create_with_cap_and_receipt(self):
        path = self.output.with_suffix(".json")
        result = self.cli("video", "submit", *CREATE, *EXECUTE, "--output", str(path), "--max-points", "8.25")
        self.assertEqual(result, json.loads(path.read_text()))
        self.assertEqual(result["id"], TASK)
        self.assertNotIn("url", result)
        self.assertEqual(self.paths().count(ROOT), 1)
        self.assertEqual(self.requests[-1][1]["Idempotency-Key"], "order-42")
        self.assertEqual(self.requests[-1][2], self.requests[-2][2])
        self.assertEqual(json.loads(self.requests[-1][2]), {**PAYLOAD, "model": MODEL})
        self.cli("video", "submit", *CREATE, *EXECUTE, "--output", str(path), code=1)
        self.assertNotIn(ROOT, self.paths())

    def test_invalid_request_or_excess_quote_stops_before_generation(self):
        for args in (["--execute"], [*EXECUTE, "--max-points", "8.24"],
                     [*EXECUTE, "--max-points", "nan"], ["--execute", "--order", "bad order"]):
            self.cli("video", "submit", *CREATE, *args, code=1)
            self.assertNotIn(ROOT, self.paths())
        for payload in [dict(PAYLOAD, model="other"), dict(PAYLOAD, duration=5),
                        dict(PAYLOAD, reference_image="x", input_reference="y"),
                        '{"prompt":"one","prompt":"two"}']:
            self.cli("video", "submit", *CREATE, *EXECUTE, payload=payload, code=1)
            self.assertNotIn(ROOT, self.paths())
        self.quote["seconds"] = 6
        self.cli("video", "submit", *CREATE, *EXECUTE, code=1)
        self.assertNotIn(ROOT, self.paths())

    def test_wrong_model_or_credential_never_posts(self):
        self.cli("video", "quote", *CREATE, key="", code=1)
        self.assertEqual(self.paths(), [])
        self.cli("video", "submit", "--model", "not-granted", "--payload", "-", *EXECUTE, code=1)
        self.assertNotIn(ROOT, self.paths())
        self.video_types = ["openai"]
        self.cli("video", "submit", *CREATE, *EXECUTE, code=1)
        self.assertNotIn(ROOT, self.paths())

    def test_post_error_no_replay_or_redirect(self):
        for status in (302, 409, 429, 504):
            self.submit_code = status
            self.cli("call", "--endpoint", "openai-video", *CREATE, *EXECUTE, code=1)
            self.assertEqual(self.paths().count(ROOT), 1)
            self.assertNotIn("/leaked", self.paths())

    def test_progress_and_charge_do_not_imply_downloadable(self):
        self.job.update(status="in_progress", progress=100, billing_status="charged")
        result = self.cli("video", "download", "--task", TASK, "--output", str(self.output), code=4)
        self.assertTrue(result["retrieving"])
        self.assertEqual(self.paths(), [ROOT + "/" + TASK])
        self.assertFalse(self.output.exists())
        self.job.update(status="failed", billing_status="released")
        result = self.cli("video", "status", "--task", TASK, code=1)
        self.assertEqual(result["billing_status"], "released")
        self.assertEqual(self.paths(), [ROOT + "/" + TASK])

    def test_bound_poll_and_download_ignore_url_in_response(self):
        with patch("lts4ai_video.time.sleep", side_effect=lambda _: self.job.update(
                status="completed", billing_status="charged")):
            v = self.cli("video", "download", "--wait", "30", "--task", TASK, "--output", str(self.output))
        self.assertEqual(self.paths(), [ROOT + "/" + TASK] * 2 + [ROOT + "/" + TASK + "/content"])
        self.assertEqual(self.output.read_bytes(), make_fake_mp4())
        self.assertEqual(v["file"]["bytes"], len(make_fake_mp4()))

    def test_first_frame_and_duration_aliases_preserved(self):
        image = "https://example.invalid/image.jpg"
        body = dict(prompt="商品", duration="5", aspect_ratio="9:16", input_reference=image)
        self.cli("video", "submit", *CREATE, *EXECUTE, payload=body)
        self.assertEqual(json.loads(self.requests[-1][2]), {**body, "model": MODEL})
        self.assertEqual(self.requests[-1][2], self.requests[-2][2])

    def test_media_array_and_long_prompt_preserved(self):
        parts = [{"type": "text", "text": "茶" * 15000}]
        for kind in ("image", "audio", "video"):
            name = kind + "_url"
            parts.append({"type": name, "role": "reference_" + kind,
                          name: {"url": "https://example.org/" + kind}})
        self.cli("video", "submit", *CREATE, *EXECUTE, payload={"content": parts})
        self.assertEqual(self.requests[-1][2], self.requests[-2][2])
        self.assertEqual(json.loads(self.requests[-1][2])["content"], parts)

    def test_conflicting_or_missing_media_never_reaches_submit(self):
        frame = "https://example.org/first.png"
        for data in [{"prompt": "x", "content": [{"type": "text", "text": "other"}]},
                     {"prompt": "x", "last_frame_image": frame},
                     {"prompt": "x", "input_reference": frame, "image": frame},
                     {"prompt": "x", "content": [{"type": "image_url", "role": "first_frame"},
                                                 {"type": "audio_url", "role": "reference_audio"}]},
                     {"content": []}, {"content": [None]}, {"prompt": "x" * 262144}]:
            self.cli("video", "submit", *CREATE, *EXECUTE, payload=data, code=1)
            self.assertNotIn(ROOT, self.paths())
            self.assertNotIn(ROOT + "/quote", self.paths())

    def test_bad_task_or_interrupted_content_never_resubmits(self):
        cmd = ["video", "download", "--output", str(self.output), "--task"]
        self.cli(*cmd, "../unsafe", code=1)
        self.assertEqual(self.paths(), [])
        self.job.update(status="completed", billing_status="charged", id="vid_" + "c" * 32)
        self.cli(*cmd, TASK, code=1)
        self.assertEqual(self.paths(), [ROOT + "/" + TASK])
        self.job["id"] = TASK
        for status in (302, 503):
            self.content_code = status
            self.cli(*cmd, TASK, code=1)
            self.assertEqual(self.paths(), [ROOT + "/" + TASK, ROOT + "/" + TASK + "/content"])
            self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
