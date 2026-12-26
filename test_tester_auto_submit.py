import contextlib
import io
import subprocess
import unittest
from unittest.mock import patch

from tester.tester_main import submit_flag


class AutoSubmitTests(unittest.TestCase):
    def check_submission(self, returncode, stdout, stderr, expected):
        output = io.StringIO()
        with patch("tester.tester_main.subprocess.run", return_value=subprocess.CompletedProcess(
            ["dojo", "submit", "pwn.college{test}"], returncode, stdout, stderr
        )) as run, contextlib.redirect_stdout(output):
            submit_flag("pwn.college{test}")
        run.assert_called_once_with(
            ["dojo", "submit", "pwn.college{test}"],
            capture_output=True, text=True, timeout=15, check=False,
        )
        self.assertEqual(output.getvalue().strip(), expected)

    def test_new_solve(self):
        self.check_submission(0, "Submitting the flag: pwn.college{test}\nSuccessfully solved the challenge!\n", "",
                              "Automatically submitting... SUCCESS: Successfully solved the challenge!")

    def test_already_solved(self):
        self.check_submission(0, "Challenge has already been solved!\n", "",
                              "Automatically submitting... SUCCESS: Challenge has already been solved!")

    def test_rejected_flag(self):
        self.check_submission(1, "", "Incorrect flag.\n",
                              "Automatically submitting... ERROR: Incorrect flag.")

    def test_missing_cli(self):
        output = io.StringIO()
        with patch("tester.tester_main.subprocess.run", side_effect=FileNotFoundError("dojo")), \
                contextlib.redirect_stdout(output):
            submit_flag("pwn.college{test}")
        self.assertEqual(output.getvalue().strip(), "Automatically submitting... ERROR: dojo")


if __name__ == "__main__":
    unittest.main()
