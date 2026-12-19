"""Workspace paths stay inside the chosen folder."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from unittest.mock import patch

from ovanllama.workspace import inspect_project, list_dir, project_context, resolve_inside


class WorkspaceTests(unittest.TestCase):
    def test_parent_segments_cannot_escape(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "note.txt").write_text("hi", encoding="utf-8")
            inside = resolve_inside("note.txt", root)
            self.assertEqual(inside, (root / "note.txt").resolve())
            with self.assertRaises(ValueError):
                resolve_inside("../outside.txt", root)

    def test_unreal_project_is_named_and_generated_folders_are_hidden(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Game.uproject").write_text(
                '{"EngineAssociation":"5.8","Modules":[{"Name":"Game"}]}',
                encoding="utf-8",
            )
            git = root / ".git"
            git.mkdir()
            (git / "HEAD").write_text("ref: refs/heads/master\n", encoding="utf-8")
            (root / "Binaries").mkdir()
            source = root / "Source"
            source.mkdir()
            (source / "Game.cpp").write_text("int main(){return 0;}\n", encoding="utf-8")
            info = inspect_project(root)
            self.assertEqual(info["kind"], "unreal")
            self.assertEqual(info["engine"], "5.8")
            self.assertEqual(info["label"], "Unreal Engine 5.8")
            self.assertEqual(info["branch"], "master")
            self.assertEqual(info["modules"], ["Game"])
            with patch("ovanllama.workspace.current_root", return_value=root.resolve()):
                listed = list_dir("")
                brief = project_context(file="Source/Game.cpp", selection="return 0")
            names = [item["name"] for item in listed["dirs"]]
            self.assertIn("Source", names)
            self.assertNotIn("Binaries", names)
            self.assertIn("Unreal Engine 5.8", brief)
            self.assertIn("Active file: Source/Game.cpp", brief)
            self.assertIn("return 0", brief)

    def test_question_pulls_a_matching_file_from_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Game.uproject").write_text('{"EngineAssociation":"5.8","Modules":[]}', encoding="utf-8")
            source = root / "Source"
            source.mkdir()
            (source / "Portal.cpp").write_text("void OpenPortal() {}\n", encoding="utf-8")
            (source / "Menu.cpp").write_text("void ShowMenu() {}\n", encoding="utf-8")
            with patch("ovanllama.workspace.current_root", return_value=root.resolve()):
                brief = project_context(query="Where is the portal opened?")
            self.assertIn("Source/Portal.cpp", brief)
            self.assertNotIn("Source/Menu.cpp", brief)


if __name__ == "__main__":
    unittest.main()
