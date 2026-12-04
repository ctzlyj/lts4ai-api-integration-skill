from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import lts4ai


class CatalogTests(unittest.TestCase):
    def test_only_authorized_image_models_are_offered_with_verified_endpoints(self):
        pricing = {"success": True, "data": [
            {"model_name": "gpt-image-2.6", "supported_endpoint_types": ["openai"]},
            {"model_name": "gemini-image-fixture", "supported_endpoint_types": ["gemini"],
             "image_request_billing": "submitted_attempt"},
            {"model_name": "private-image", "supported_endpoint_types": ["image-generation"]},
        ]}
        models = {"data": [{"id": key} for key in (
            "gpt-image-2.6", "gemini-image-fixture", "token-only-id",
        )]}
        with patch.object(lts4ai, "request_json", side_effect=[pricing, models]) as get:
            entries = {row["id"]: row for row in lts4ai.catalog("https://lts4ai.test", "fixture")}
        self.assertNotIn("private-image", entries)
        self.assertEqual(set(entries["gpt-image-2.6"]["endpoints"]), {"image-generation", "image-edit"})
        self.assertEqual(entries["gemini-image-fixture"]["capabilities"], ["image"])
        self.assertEqual(entries["token-only-id"]["endpoints"], {})
        self.assertIsNone(get.call_args_list[0].args[1])

    def test_gemini_and_chat_inline_outputs_keep_original_bytes(self):
        gemini = {"candidates": [{"content": {"parts": [
            {"inlineData": {"mimeType": "image/png", "data": "AAEC"}},
        ]}}]}
        chat = {"choices": [{"message": {"images": [
            {"image_url": {"url": "data:image/png;base64,AAEC"}},
        ]}}]}
        for response in (gemini, chat):
            self.assertEqual(lts4ai.image_from_json(response), bytes([0, 1, 2]))

    def test_prepared_native_request_uses_the_exact_model_in_the_path(self):
        path, payload = lts4ai.payload_for(lts4ai.ROUTES["gemini"], "vendor/image", {"contents": []}, True)
        self.assertEqual(path, "/v1beta/models/vendor%2Fimage:generateContent")
        self.assertNotIn("model", payload)
        with self.assertRaises(ValueError):
            lts4ai.payload_for(lts4ai.ROUTES["image-generation"], "model", {"n": 2}, True)


class CodingCheckTests(unittest.TestCase):
    def check(self, model, client, rows, visible=None, origin="https://api.lts4ai.com", family=None):
        calls = []

        def catalog_get(url, key, timeout):
            calls.append((url, key))
            if url == origin + "/api/pricing":
                return {"success": True, "data": rows}
            if url == origin + "/v1/models" and key == "fixture-key":
                return {"data": visible}
            self.fail("unexpected URL or credential")

        env = {"LTS4AI_BASE_URL": origin + "/v1", "LTS4AI_API_KEY": "" if visible is None else "fixture-key"}
        selection = ["--list"] if model is None else ["--model", model]
        argv = ["lts4ai.py", "coding-check", "--client", client, *selection]
        if family is not None:
            argv.extend(["--family", family])
        with patch.dict(os.environ, env), patch.object(sys, "argv", argv), \
                patch.object(lts4ai, "request_json", catalog_get), \
                patch("urllib.request.build_opener", side_effect=AssertionError("unexpected HTTP request")), \
                redirect_stdout(io.StringIO()) as output:
            code = lts4ai.main()
        self.assertNotIn("fixture-key", output.getvalue())
        self.assertEqual(calls[0], (origin + "/api/pricing", None))
        self.assertEqual(len(calls), 1 if visible is None else 2)
        result = json.loads(output.getvalue())
        if model is None:
            self.assertEqual(code, 0)
        else:
            self.assertEqual(result["model"], model)
            self.assertEqual(code, 0 if result["status"] in {"candidate", "public_preview"} else 3)
        return result

    def test_codex_list_claude_family_keeps_exact_ids_and_key_scope(self):
        rows = [
            {"model_name": "vendor/sonnet--max", "tags": "text, Claude", "supported_endpoint_types": ["openai-response"]},
            {"model_name": "claude-fable-5-2", "supported_endpoint_types": ["openai-response"]},
            {"model_name": "vendor/claude-like", "tags": "gemini", "supported_endpoint_types": ["anthropic", "openai-response"]},
            {"model_name": "inaccessible", "tags": ["claude"], "supported_endpoint_types": ["openai-response"]},
            {"model_name": "unsupported", "tags": ["claude"], "supported_endpoint_types": ["anthropic"]},
        ]
        token = [{"id": row["model_name"]} for row in rows if row["model_name"] != "inaccessible"]
        result = self.check(None, "codex", rows, token, family="Claude")
        self.assertEqual([row["id"] for row in result["models"]], ["claude-fable-5-2", "vendor/sonnet--max"])
        self.assertEqual(result["access"], "visible")

    def test_list_candidates_reads_each_catalog_once_and_limits_results_to_token(self):
        rows = [
            {"model_name": "claude-fable-5-2", "supported_endpoint_types": ["openai-response"]},
            {"model_name": "vendor/text", "supported_endpoint_types": ["openai-response"]},
            {"model_name": "gpt-6.1-sol", "supported_endpoint_types": ["openai"]},
            {"model_name": "vendor/art", "supported_endpoint_types": ["openai-response", "image-generation"]},
        ]
        preview = self.check(None, "codex", rows)
        self.assertEqual(preview["access"], "unverified")
        self.assertEqual([row["id"] for row in preview["models"]], ["claude-fable-5-2", "vendor/text"])
        self.assertIn("simulated upstream", preview["models"][0]["tool_roundtrip"])
        result = self.check(None, "codex", rows, [{"id": "vendor/text"}, {"id": "gpt-6.1-sol"}])
        self.assertEqual(result["access"], "visible")
        self.assertEqual(result["models"], [{"id": "vendor/text", "protocol_evidence": "public_catalog",
                                            "tool_roundtrip": "unverified"}])
        self.assertEqual(self.check(None, "codex", rows, [])["models"], [])

    def test_exact_case_sensitive_ids_public_preview_and_key_scope(self):
        model = "vendor/image-studio-copywriter"
        rows = [{"model_name": model, "supported_endpoint_types": ["openai-response"]}]
        preview = self.check(model, "codex", rows)
        self.assertEqual((preview["status"], preview["access"]), ("public_preview", "unverified"))
        result = self.check(model, "codex", rows, [{"id": model}])
        self.assertEqual((result["status"], result["access"]), ("candidate", "visible"))
        self.assertEqual(self.check(model, "codex", rows, [{"id": model.upper()}])["status"], "model_not_visible")
        self.assertEqual(self.check(model.upper(), "codex", rows)["status"], "not_in_public_catalog")

    def test_chat_compatibility_does_not_imply_coding_or_text(self):
        model = "vendor/art"
        for types, fields, status in [
            (["openai"], {}, "candidate"),
            (["openai"], {"image_request_billing": "submitted_attempt"}, "non_text_model"),
            (["openai", "image-generation"], {}, "non_text_model"),
            (["embeddings"], {}, "non_text_model"),
            (["speech"], {}, "non_text_model"),
            (["openai", "openai-video"], {}, "primary_text_model_unconfirmed"),
            (["openai", "jina-rerank"], {}, "primary_text_model_unconfirmed"),
        ]:
            rows = [{"model_name": model, "supported_endpoint_types": types, **fields}]
            with self.subTest(types=types, fields=fields):
                self.assertEqual(self.check(model, "chat-completions", rows, [{"id": model}])["status"], status)
        rows = [{"model_name": model, "supported_endpoint_types": ["openai"]}]
        self.assertEqual(self.check(model, "codex", rows)["status"], "endpoint_not_listed")

    def test_claude_code_needs_both_model_family_and_messages(self):
        model = "vendor/claude-lookalike"
        for tags, types, status in [
            ("gemini", ["anthropic"], "claude_family_unconfirmed"),
            ("", ["anthropic"], "claude_family_unconfirmed"),
            ("claude", ["openai"], "endpoint_not_listed"),
            ("text, claude", ["anthropic"], "candidate"),
        ]:
            with self.subTest(tags=tags, types=types):
                rows = [{"model_name": model, "tags": tags, "supported_endpoint_types": types}]
                self.assertEqual(self.check(model, "claude-code", rows, [{"id": model}])["status"], status)

    def test_missing_or_conflicting_endpoint_metadata(self):
        model = "vendor/private"
        self.assertEqual(self.check(model, "codex", [], [{"id": model}])["status"], "metadata_missing")
        rows = [{"model_name": model, "supported_endpoint_types": ["openai-response"]}]
        token = [{"id": model, "supported_endpoint_types": ["openai"]}]
        self.assertEqual(self.check(model, "codex", rows, token)["status"], "metadata_conflict")
        token[0]["supported_endpoint_types"] = ["openai-response"]
        matched = self.check(model, "codex", rows, token)
        self.assertEqual(matched["protocol_evidence"], "public_and_token_catalogs")
        self.assertEqual(matched["tool_roundtrip"], "unverified")
        token[0]["supported_endpoint_types"].append("image-generation")
        self.assertEqual(self.check(model, "codex", rows, token)["status"], "primary_text_model_unconfirmed")

    def test_historical_evidence_bound_to_exact_model_origin_and_client(self):
        model = "gpt-6.1-sol"
        for name, origin, expected in [
            (model, "https://api.lts4ai.com", "historical_only"),
            (model + "--pro", "https://api.lts4ai.com", "endpoint_not_listed"),
            (model, "https://other.example", "endpoint_not_listed"),
        ]:
            rows = [{"model_name": name, "supported_endpoint_types": ["openai"]}]
            with self.subTest(name=name, origin=origin):
                self.assertEqual(self.check(name, "codex", rows, origin=origin)["status"], expected)
        for name, client, verified in [
            ("claude-fable-5-2", "codex", True), ("claude-fable-5-2--max", "codex", False),
            ("claude-fable-5-2", "claude-code", False),
        ]:
            rows = [{"model_name": name, "supported_endpoint_types": ["openai-response", "anthropic"]}]
            with self.subTest(name=name, client=client):
                result = self.check(name, client, rows)
                self.assertEqual(result["status"], "public_preview")
                self.assertEqual("simulated upstream" in result["tool_roundtrip"], verified)
        rows = [{"model_name": "claude-opus-5-5", "tags": "claude", "supported_endpoint_types": ["openai-response"]}]
        base = self.check("claude-opus-5-5", "codex", rows)
        self.assertIn("local simulated Claude", base["tool_roundtrip"])
        self.assertIn("403", base["last_supplier_check"])
        haiku = "claude-haiku-5-5"
        haiku_row = {"model_name": haiku, "tags": "claude", "supported_endpoint_types": ["openai-response"]}
        self.assertIn("target visible", self.check(haiku, "codex", [haiku_row])["last_supplier_check"])
        other = self.check("claude-opus-5-5", "codex", rows, origin="https://other.example")
        self.assertEqual(other["tool_roundtrip"], "unverified")
        self.assertNotIn("last_supplier_check", other)


class RequestTests(unittest.TestCase):
    def setUp(self):
        self.posts = []
        self.status = 200
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_json(self, status, body):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("x-request-id", "fixture-id")
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                if self.path == "/api/pricing":
                    self.send_json(200, {"success": True, "data": [{"model_name": "gpt-image-2.6"}]})
                elif self.path == "/v1/models" and self.headers["Authorization"] == "Bearer fixture-key":
                    self.send_json(200, {"data": [{"id": "gpt-image-2.6"}]})
                else:
                    self.send_json(404, {})

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                owner.posts.append((self.path, self.headers["Content-Type"], body))
                self.send_json(owner.status, {"data": [{"b64_json": "AAEC"}]})

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.output = self.directory / "image.png"
        self.reference = self.directory / "reference.png"
        self.reference.write_bytes(b"fixture-reference")

    def stop_server(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def run_call(self, endpoint, *args):
        command = [sys.executable, str(Path(lts4ai.__file__)), "call", "--model", "gpt-image-2.6",
                   "--endpoint", endpoint, "--payload", "-", *args]
        env = {**os.environ, "LTS4AI_BASE_URL": f"http://127.0.0.1:{self.server.server_port}/v1",
               "LTS4AI_API_KEY": "fixture-key"}
        result = subprocess.run(command, input='{"prompt":"fixture"}', text=True, capture_output=True,
                                timeout=10, env=env)
        self.assertNotIn("fixture-key", result.stdout + result.stderr)
        return result

    def test_dry_run_then_single_billable_edit_and_original_output(self):
        args = ["--file", f"image={self.reference}", "--save-image", str(self.output)]
        self.assertEqual(self.run_call("image-edit", *args).returncode, 0)
        self.assertEqual(self.posts, [])
        result = self.run_call("image-edit", *args, "--execute")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.posts), 1)
        path, content_type, body = self.posts[0]
        self.assertEqual(path, "/v1/images/edits")
        self.assertIn("multipart/form-data", content_type)
        self.assertIn(b"fixture-reference", body)
        self.assertIn(b"gpt-image-2.6", body)
        self.assertEqual(self.output.read_bytes(), bytes([0, 1, 2]))

    def test_timeout_like_response_sends_no_second_post(self):
        self.status = 504
        result = self.run_call("image-generation", "--execute")
        self.assertEqual(result.returncode, 1)
        self.assertIn("504", result.stderr)
        self.assertEqual(len(self.posts), 1)
