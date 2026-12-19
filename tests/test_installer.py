"""Ollama install flow without downloading the real installer."""

from __future__ import annotations

import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch

from ovanllama.installer import ensure_ollama, install_events, ollama_executable


class InstallerTests(unittest.TestCase):
    def test_finds_a_standard_windows_install(self) -> None:
        with patch("ovanllama.installer.shutil.which", return_value=None), patch(
            "ovanllama.installer._candidate_paths",
            return_value=[Path(__file__)],
        ):
            found = ollama_executable()
        self.assertEqual(found, Path(__file__))

    def test_already_installed_does_not_download(self) -> None:
        async def collect() -> list[dict]:
            with patch("ovanllama.installer.ollama_executable", return_value=Path("ollama.exe")):
                return [event async for event in install_events()]

        events = asyncio.run(collect())
        self.assertEqual(events[0]["status"], "already-installed")
        self.assertEqual(len(events), 1)

    def test_sync_setup_skips_download_when_ollama_is_present(self) -> None:
        seen: list[dict] = []
        with patch("ovanllama.installer.ollama_executable", return_value=Path("ollama.exe")):
            result = ensure_ollama(seen.append)
        self.assertEqual(result["status"], "already-installed")
        self.assertEqual(seen[0]["status"], "already-installed")


if __name__ == "__main__":
    unittest.main()
