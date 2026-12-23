import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tester.tester_main import validate_user_test_files


class UserTestValidationTests(unittest.TestCase):
    def test_missing_and_unchanged_starter_tests_get_actionable_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            templates = root / "templates"
            students = root / "students"
            templates.mkdir()
            students.mkdir()
            starter = {"input": ["Enter a word here"], "output": ["Translation: expected-result-here"]}
            for name in ("utest1.json", "utest2.json"):
                (templates / name).write_text(json.dumps(starter))
            # Formatting changes alone do not make this a new test case.
            (students / "utest1.json").write_text(json.dumps(starter, indent=2))

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                valid = validate_user_test_files(
                    [str(students / "utest1.json"), str(students / "utest2.json")], str(templates)
                )
            self.assertFalse(valid)
            self.assertIn("still matches the starter template", output.getvalue())
            self.assertIn("User test missing", output.getvalue())
            self.assertIn("'output' list", output.getvalue())

    def test_edited_test_is_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            templates = root / "templates"
            students = root / "students"
            templates.mkdir()
            students.mkdir()
            (templates / "utest1.json").write_text('{"input": ["placeholder"], "output": ["placeholder"]}')
            (students / "utest1.json").write_text('{"input": ["apple"], "output": ["applehay"]}')
            self.assertTrue(validate_user_test_files([str(students / "utest1.json")], str(templates)))


if __name__ == "__main__":
    unittest.main()
