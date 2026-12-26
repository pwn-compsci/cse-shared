import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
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

    def test_exam_wrapper_submits_from_callers_environment(self):
        script = (Path(__file__).parent / "common/exam_tester.sh").read_text()
        function = script.split("show_results_and_submit() {", 1)[1].split(
            "# Check if cserver.py exists", 1
        )[0]
        command = """show_results_and_submit() {""" + function + """
dojo() {
    [[ "$DOJO_AUTH_TOKEN" == student-token ]] || return 1
    printf 'SUBMITTED:%s\\n' "$2"
}
show_results_and_submit
"""
        result = subprocess.run(
            ["bash", "-c", command],
            input="STDOUT:\nAll tests passed\nTESTER_AUTO_SUBMIT_FLAG=pwn.college{test}\nEXIT CODE: 0\n",
            text=True,
            capture_output=True,
            env={"DOJO_AUTH_TOKEN": "student-token", "PATH": "/usr/bin:/bin"},
            check=True,
        )
        self.assertEqual(
            result.stdout,
            "STDOUT:\nAll tests passed\nSUBMITTED:pwn.college{test}\nEXIT CODE: 0\n",
        )
        self.assertEqual(result.stderr, "")

    def test_normal_shell_wrapper_defers_submission(self):
        config = (Path(__file__).parent / "common/.bashrc.config.sh").read_text()
        functions = "    cse_submit_tester_output() {" + config.split(
            "    cse_submit_tester_output() {", 1
        )[1].split("    alias bat=", 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            fake_tester = Path(directory) / "tester"
            fake_tester.write_text(
                "#!/bin/bash\n"
                "if [[ $1 == --defer-submit ]]; then\n"
                "  echo 'Tests passed'\n"
                "  echo 'TESTER_AUTO_SUBMIT_FLAG=pwn.college{test}'\n"
                "else\n"
                "  echo 'Tests passed without auto-submit'\n"
                "fi\n"
            )
            fake_tester.chmod(0o755)
            fake_dojo = Path(directory) / "dojo"
            fake_dojo.write_text(
                "#!/bin/bash\n"
                "[[ $DOJO_AUTH_TOKEN == student-token ]] || exit 9\n"
                "printf 'Submitted:%s\\n' \"$2\"\n"
            )
            fake_dojo.chmod(0o755)
            environment = dict(os.environ, PATH=f"{directory}:/usr/bin:/bin",
                               DOJO_AUTH_TOKEN="student-token", clevel_work_dir=directory)
            result = subprocess.run(
                ["bash", "-c", functions + "\ntester"],
                env=environment, text=True, capture_output=True, check=True,
            )
            self.assertEqual(result.stdout, "Tests passed\nSubmitted:pwn.college{test}\n")
            self.assertNotIn("TESTER_AUTO_SUBMIT_FLAG", result.stdout)
            self.assertEqual((Path(directory) / "tester.log").read_text(), result.stdout)

            manual = subprocess.run(
                ["bash", "-c", functions + "\ntester --noauth"],
                env=environment, text=True, capture_output=True, check=True,
            )
            self.assertEqual(manual.stdout, "Tests passed without auto-submit\n")


if __name__ == "__main__":
    unittest.main()
