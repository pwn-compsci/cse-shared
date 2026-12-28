import contextlib
import io
import signal
import subprocess
import unittest
from unittest.mock import patch

from tester import tester_main


class TesterDiagnosticTests(unittest.TestCase):
    def test_output_mismatch_does_not_suggest_a_segfault_or_regex(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            tester_main.failed_test_message(
                "/tmp/main.bin", [], "apple\n", "sample", "Translate a word",
                expected_output=["Translation: applehay"],
            )
        message = output.getvalue().lower()
        self.assertIn("compare your output", message)
        self.assertNotIn("segmentation fault", message)
        self.assertNotIn("wildcard", message)
        self.assertNotIn("`.*`", message)

    def test_only_sigsegv_reports_segmentation_fault(self):
        for status, expected in ((-signal.SIGSEGV, True), (139, False), (2, False)):
            with self.subTest(status=status):
                output = io.StringIO()
                error = subprocess.CalledProcessError(status, ["/tmp/main.bin"], output="", stderr="")
                with patch.object(tester_main.subprocess, "run", side_effect=error):
                    with contextlib.redirect_stdout(output):
                        with self.assertRaises(SystemExit) as exit_result:
                            tester_main.run_target_program(
                                "sample", "/tmp", "/tmp/main.bin", [], "apple\n", environmentVar={}
                            )
                self.assertEqual(exit_result.exception.code, 121)
                self.assertEqual("Segmentation fault" in output.getvalue(), expected)

    def test_crash_does_not_reveal_hidden_input(self):
        output = io.StringIO()
        error = subprocess.CalledProcessError(-signal.SIGSEGV, ["/tmp/main.bin"], output="", stderr="")
        with patch.object(tester_main.subprocess, "run", side_effect=error):
            with contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit):
                    tester_main.run_target_program(
                        "hidden", "/tmp", "/tmp/main.bin", [], "secret-input", hidden_test=True,
                        environmentVar={},
                    )
        self.assertIn("Program Input    : HIDDEN", output.getvalue())
        self.assertNotIn("secret-input", output.getvalue())


if __name__ == "__main__":
    unittest.main()
