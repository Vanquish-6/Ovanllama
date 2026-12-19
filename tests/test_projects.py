"""Each folder keeps its own MCP servers and routines."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ovanllama.bots import delete_bot, list_bots, save_bot, save_routine as save_bot_routine
from ovanllama.mcpconfig import project_servers
from ovanllama.projects import list_projects, remember_project
from ovanllama.routines import delete_routine, list_routines, save_routine


class ProjectLibraryTests(unittest.TestCase):
    def test_opening_two_folders_keeps_both(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "one"
            second = Path(folder) / "two"
            first.mkdir()
            second.mkdir()
            library = Path(folder) / "projects.json"
            with patch("ovanllama.projects.LIBRARY_PATH", library):
                remember_project(first)
                remember_project(second)
                names = [item["name"] for item in list_projects()]
            self.assertEqual(names, ["two", "one"])


class McpTests(unittest.TestCase):
    def test_folder_mcp_does_not_leak_into_another_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder) / "game"
            notes = Path(folder) / "notes"
            game.mkdir()
            notes.mkdir()
            (game / ".mcp.json").write_text(
                json.dumps({"mcpServers": {"unreal-mcp": {"type": "http", "url": "http://127.0.0.1:8000/mcp"}}}),
                encoding="utf-8",
            )
            self.assertEqual(project_servers(game)[0]["name"], "unreal-mcp")
            self.assertEqual(project_servers(notes), [])


class DedicatedBotTests(unittest.TestCase):
    def test_bots_and_their_routines_are_not_stored_in_a_project(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            library = Path(folder) / "bots.json"
            project = Path(folder) / "game"
            project.mkdir()
            with patch("ovanllama.bots.LIBRARY_PATH", library):
                bot = save_bot("Scout", "Look through the open folder and report what changed.", "ask_re_lookup")
                save_bot_routine(bot["id"], "Morning pass", "Summarize what is new.", "ask_re_lookup")
                stored = list_bots()
            self.assertEqual(stored[0]["name"], "Scout")
            self.assertEqual(stored[0]["routines"][0]["name"], "Morning pass")
            self.assertFalse((project / ".ovanllama" / "bots.json").exists())
            with patch("ovanllama.bots.LIBRARY_PATH", library):
                delete_bot(bot["id"])
                self.assertEqual(list_bots(), [])


class RoutineTests(unittest.TestCase):
    def test_routines_stay_inside_the_project_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            saved = save_routine(root, "Check collision", "Look at walkable collision.", "architect_debug")
            again = list_routines(root)
            self.assertEqual(again[0]["id"], saved["id"])
            self.assertEqual(again[0]["mode"], "architect_debug")
            self.assertTrue((root / ".ovanllama" / "routines.json").is_file())
            delete_routine(root, saved["id"])
            self.assertEqual(list_routines(root), [])


if __name__ == "__main__":
    unittest.main()
