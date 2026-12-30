"""Offline HTTP contract checks. No engine, download, or real audio generation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import main


class ApiValidationTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()
        self.client.application.logger.disabled = True
        self.addCleanup(setattr, self.client.application.logger, "disabled", False)

    def post(self, route, payload):
        return self.client.post(route, data=json.dumps(payload),
                                content_type="application/json")

    def assert_bad_request(self, response):
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.is_json)
        self.assertIsInstance(response.json.get("error"), str)

    def test_non_object_payloads_rejected_on_all_three_routes(self):
        with patch.object(main, "generate") as generate, \
             patch.object(main, "start_install") as install, \
             patch.object(main, "start_verify") as verify:
            for route in ("/api/speak", "/api/install", "/api/verify"):
                for value in (None, [], [1], "", "hello", 0, 42, False, True):
                    with self.subTest(route=route, value=value):
                        self.assert_bad_request(self.post(route, value))
            generate.assert_not_called()
            install.assert_not_called()
            verify.assert_not_called()

    def test_invalid_json_rejected(self):
        for route in ("/api/speak", "/api/install", "/api/verify"):
            with self.subTest(route=route):
                response = self.client.post(route, data="{", content_type="application/json")
                self.assert_bad_request(response)

    def test_non_text_input_never_reaches_generation(self):
        with patch.object(main, "generate") as generate:
            for text in (None, True, False, [], [1], {}, 42):
                with self.subTest(text=text):
                    self.assert_bad_request(self.post("/api/speak", {"text": text}))
            generate.assert_not_called()

    def test_empty_and_overlong_text_rejected(self):
        with patch.object(main, "generate") as generate:
            for text in ("", "   ", "a" * 12001):
                with self.subTest(text_length=len(text)):
                    self.assert_bad_request(self.post("/api/speak", {"text": text}))
            generate.assert_not_called()

    def test_valid_turkish_text_and_numeric_string_rate_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            sample = Path(directory) / "fixture.wav"
            sample.write_bytes(b"offline-response-fixture")
            with patch.object(main, "generate", return_value=sample) as generate:
                response = self.post("/api/speak", {
                    "text": " Çağrı, ışık, üç çiçek. ",
                    "voice": "edge-emel", "speed": "1.25"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, b"offline-response-fixture")
                response.close()
                generate.assert_called_once_with("Çağrı, ışık, üç çiçek.", "edge-emel", 1.25)

    def test_valid_install_and_verify_dispatch_unchanged(self):
        with patch.object(main, "start_install", return_value=("install", True)) as install, \
             patch.object(main, "start_verify", return_value="verify") as verify:
            response = self.post("/api/install", {"voice": "piper-dfki"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, {"task_id": "install", "created": True})
            response = self.post("/api/verify", {"voice": "piper-dfki"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, {"task_id": "verify"})
            install.assert_called_once_with("piper-dfki")
            verify.assert_called_once_with("piper-dfki")


if __name__ == "__main__":
    unittest.main()
