"""Agent mode routing without a running Ollama."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from ovanllama.errors import translate
from ovanllama.router import resolve


class RouterTests(unittest.TestCase):
    def test_ask_uses_qwen4_without_a_gpu_layer_count(self) -> None:
        route = resolve("ask_re_lookup", "primary", installed={"qwen4:35b-a3b"})
        self.assertTrue(route["ready"])
        self.assertEqual(route["model"], "qwen4:35b-a3b")
        self.assertFalse(route["think"])
        self.assertNotIn("num_gpu", route)

    def test_missing_local_model_offers_a_download(self) -> None:
        route = resolve("ask_re_lookup", "primary", installed=set())
        self.assertFalse(route["ready"])
        self.assertEqual(route["download"], "qwen4:35b-a3b")

    def test_installed_fast_model_stands_in_until_qwen4_is_present(self) -> None:
        route = resolve("ask_re_lookup", "primary", installed={"qwen3:8b"})
        self.assertTrue(route["ready"])
        self.assertEqual(route["model"], "qwen3:8b")
        self.assertIn("qwen3:8b", route["notice"])

    def test_build_without_a_key_is_not_ready(self) -> None:
        with patch("ovanllama.router.provider_ready", return_value=False):
            route = resolve("code_server_repo", "primary", installed=set())
        self.assertFalse(route["ready"])
        self.assertEqual(route["provider"], "openrouter")
        self.assertIn("key", (route["reason"] or "").lower())

    def test_use_secondary_on_ask_turns_thinking_on(self) -> None:
        route = resolve("ask_re_lookup", "secondary", installed={"qwen4:35b-a3b"})
        self.assertTrue(route["think"])
        self.assertEqual(route["slot"], "secondary")


class ErrorTests(unittest.TestCase):
    def test_offline_ollama_has_a_start_action(self) -> None:
        info = translate("Cannot reach Ollama: connection refused")
        self.assertEqual(info["message"], "Ollama isn't running.")
        self.assertEqual(info["actions"][0]["id"], "start_ollama")

    def test_missing_ollama_offers_an_install(self) -> None:
        info = translate("Cannot reach Ollama: connection refused", installed=False)
        self.assertEqual(info["message"], "Ollama isn't installed.")
        self.assertEqual(info["actions"][0]["id"], "install_ollama")


if __name__ == "__main__":
    unittest.main()
