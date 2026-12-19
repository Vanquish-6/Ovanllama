"""Learning colors, errors, and formatting."""

from __future__ import annotations

import unittest

from desktop.colors import find_error, format_code, tokens


class ColorTests(unittest.TestCase):
    def test_python_colors_actions_text_and_notes(self) -> None:
        kinds = {kind for _, _, kind in tokens('def greet():\n    # hi\n    return "ok"\n', "py")}
        self.assertIn("action", kinds)
        self.assertIn("text", kinds)
        self.assertIn("note", kinds)

    def test_python_error_names_the_line(self) -> None:
        message = find_error("def broken(\n", "py")
        self.assertIn("Line", message)

    def test_json_is_formatted_with_line_breaks(self) -> None:
        formatted = format_code('{"name":"ACDM"}', "json")
        self.assertIn("\n", formatted)
        self.assertEqual(find_error(formatted, "json"), "")


if __name__ == "__main__":
    unittest.main()
