"""Proposed changes, project commands, and autocomplete helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ovanllama.complete import explain
from ovanllama.diffs import apply_change, parse_reply, preview, review_rows, side_by_side
from ovanllama.shell import run_command


SAMPLE = """Here is the change.

```ovan-change
file: src/app.py
<<<<<<< SEARCH
print("old")
=======
print("new")
>>>>>>> REPLACE
```"""

TIGHT = """```ovan-change
file: src/app.py
<<<<<<< SEARCH
print("old")
=======
print("new")
>>>>>>> REPLACE
```"""

RUN = """```ovan-run
python -m py_compile src/app.py
```
"""


class DiffTests(unittest.TestCase):
    def test_reply_yields_a_change_and_a_command(self) -> None:
        parsed = parse_reply(SAMPLE + "\n" + RUN)
        self.assertEqual(parsed["changes"][0]["path"], "src/app.py")
        self.assertIn('print("old")', parsed["changes"][0]["old"])
        self.assertEqual(parsed["commands"], ["python -m py_compile src/app.py"])
        self.assertEqual(parse_reply(TIGHT)["changes"][0]["new"].strip(), 'print("new")')

    def test_accept_writes_only_the_matched_text(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "src"
            source.mkdir()
            (source / "app.py").write_text('print("old")\nprint("keep")\n', encoding="utf-8")
            change = parse_reply(SAMPLE)["changes"][0]
            with patch("ovanllama.workspace.current_root", return_value=root.resolve()), patch(
                "ovanllama.diffs.current_root", return_value=root.resolve()
            ):
                shown = preview(change)
                self.assertEqual(shown["error"], "")
                apply_change(change)
                saved = (source / "app.py").read_text(encoding="utf-8")
            self.assertIn('print("new")', saved)
            self.assertIn('print("keep")', saved)
            self.assertNotIn('print("old")', saved)

    def test_side_by_side_marks_the_changed_line(self) -> None:
        rows = side_by_side('print("old")\n', 'print("new")\n')
        kinds = {row["kind"] for row in rows}
        self.assertIn("change", kinds)

    def test_review_keeps_the_changed_line_in_a_long_file(self) -> None:
        old = "\n".join(f"line {n}" for n in range(30)) + "\n"
        new = old.replace("line 20", "line twenty")
        rows = review_rows(old, new)
        text = "\n".join(row["new"] for row in rows)
        self.assertIn("line twenty", text)
        self.assertNotIn("line 0", text)


class ShellTests(unittest.TestCase):
    def test_command_runs_inside_the_open_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "marker.txt").write_text("here", encoding="utf-8")
            with patch("ovanllama.shell.current_root", return_value=root.resolve()):
                result = run_command("Get-Content marker.txt")
            self.assertTrue(result["ok"])
            self.assertIn("here", result["output"])


class CompleteTests(unittest.TestCase):
    def test_simple_mode_names_the_suggestion(self) -> None:
        text = explain("return total")
        self.assertIn("return total", text)
        self.assertIn("Tab", text)


if __name__ == "__main__":
    unittest.main()
