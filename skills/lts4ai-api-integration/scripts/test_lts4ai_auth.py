import json
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch
import lts4ai_auth as auth
import lts4ai_assets as assets
import lts4ai_video as video


class SecureDesktopTests(unittest.TestCase):
    def test_credentials_are_scoped_to_official_origin(self):
        with patch.dict(os.environ, {"LTS4AI_API_KEY": ""}), patch.object(auth, "vault", return_value="test-only") as store:
            self.assertEqual(auth.read_key(auth.ORIGIN), "test-only")
            self.assertIsNone(auth.read_key("https://api.lts4ai.com.invalid"))
            self.assertIsNone(auth.read_key("http://127.0.0.1:5000"))
            self.assertEqual(store.call_count, 1)

    @unittest.skipUnless(os.name == "nt", "Windows Credential Manager only")
    def test_windows_disposable_roundtrip(self):
        target = "LTS4AI/Test/" + secrets.token_hex(16)
        value = "test-only-" + secrets.token_hex(18)
        self.assertIsNone(auth._windows("read", target=target))
        try:
            self.assertTrue(auth._windows("write", value, target))
            self.assertTrue(secrets.compare_digest(value, auth._windows("read", target=target)))
        finally:
            auth._windows("delete", target=target)
        self.assertIsNone(auth._windows("read", target=target))

    def test_key_validation_and_cancellation(self):
        with self.assertRaises(ValueError):
            auth.normalize("not a real\nkey")
        with patch.object(auth, "json_request", return_value={"data": [{"id": "other"}]}):
            with self.assertRaises(ValueError):
                auth.validate("fixture", "minimax-h3-15s")
        with self.assertRaises(ValueError):
            auth.connect(opener=lambda url: False)

    def test_yuan_and_legacy_agree(self):
        self.assertEqual(video.money({"amount_cny": 1.95, "currency": "CNY", "points": 87.75}),
                         {"amount_cny": 1.95, "currency": "CNY"})
        self.assertEqual(video.money({"points": 87.75})["amount_cny"], 1.95)
        for obj in ({"amount_cny": 1}, {"amount_cny": 0, "currency": "CNY"},
                    {"currency": "CNY", "amount_cny": 1, "points": 87.75},
                    {"currency": "USD", "amount_cny": 1}, {"points": True}):
            with self.assertRaises(ValueError):
                video.money(obj)

    def test_upload_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = Path(tmp, "主图 1.jpg")
            name.write_bytes(b"fixture")
            with patch.object(assets, "ticket", side_effect=OSError("internal")):
                for origin in (auth.ORIGIN, "https://example.org"):
                    with self.assertRaises(ValueError):
                        assets.upload(origin, "fixture-key", "minimax-h3-15s", name, "image")
            with patch.object(assets, "upload") as uploader:
                with self.assertRaises(ValueError):
                    assets.attach({"prompt": "product", "model": "minimax-h3-15s"},
                                  [("reference_image", name), ("reference_audio", name)], auth.ORIGIN, "fixture")
                uploader.assert_not_called()

    def test_local_motion_and_frames_are_not_dropped(self):
        self.assertEqual(len(assets.CAPABILITIES), 20)
        with tempfile.TemporaryDirectory() as tmp:
            files = [("reference_image", "cast.png"), ("reference_image", "product.png"),
                     ("reference_video", "motion.mp4")]
            sources = [(role, Path(tmp, name)) for role, name in files]
            for _, path in sources:
                path.write_bytes(b"fixture")
            obj = {"prompt": "展示", "model":"seedance-2.5-720p-pro"}
            with patch.object(assets, "upload", return_value="https://example.org/media"):
                assets.attach(obj, sources, auth.ORIGIN, "dummy")
            self.assertEqual([v["role"] for v in obj["content"][1:]], [r for r, _ in files])
            with patch.object(assets, "upload") as up:
                with self.assertRaises(ValueError):
                    assets.attach({"model":"minimax-h3-15s","prompt":"展示"},
                                  [("first_frame", sources[0][1])], auth.ORIGIN, "dummy")
                up.assert_not_called()
