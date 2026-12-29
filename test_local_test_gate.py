import json
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tester import local_test_gate
from tester import tester_main


class LocalTestGateTests(unittest.TestCase):
    def test_starter_prompt_edits_input_and_multiple_expected_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            templates = root / "templates"
            cases = root / "user_tests"
            templates.mkdir()
            cases.mkdir()
            starter = {"description": "Check two results", "args": [],
                       "input": ["q"], "output": ["replace with your predicted output line"]}
            template = templates / "first.json"
            case = cases / "first.json"
            template.write_text(json.dumps(starter))
            case.write_text(json.dumps(starter))
            with patch.object(local_test_gate.sys, "stdin") as stdin, \
                 patch("builtins.input", side_effect=["yes", "l", "q", "/done",
                                                     "Room heading", "Visible item", ""]), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                stdin.isatty.return_value = True
                local_test_gate.prompt_for_predictions([case], templates)
            saved = json.loads(case.read_text())
            self.assertEqual(saved["input"], ["l", "q"])
            self.assertEqual(saved["output"], ["Room heading", "Visible item"])
            self.assertIn("this same JSON file", output.getvalue())
            self.assertIn("selftest builds your program", output.getvalue())
            self.assertIn("The JSON 'input' list", output.getvalue())
            self.assertIn("multiple results", output.getvalue())

    def test_official_compiler_uses_strict_c11_flags_for_pilot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.c").write_text("int main(void) { return 0; }\n")
            config = root / "level.json"
            config.write_text('{"strictC11Defaults": true}')
            with patch.object(tester_main, "LEVEL_CONFIG_FP", str(config)), \
                 patch.object(tester_main, "ED_ENV", True), \
                 patch.object(tester_main.subprocess, "run") as run:
                self.assertTrue(tester_main.compile_program(str(root)))
            command = run.call_args.args[0]
            for flag in ("-std=c11", "-Wall", "-Wextra", "-Werror", "-g"):
                self.assertIn(flag, command)

    def test_one_local_pass_allows_one_tester_attempt_for_exact_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            tests = work / "user_tests"
            tests.mkdir(parents=True)
            source = work / "main.c"
            source.write_text("int main(void) { return 0; }\n")
            case = tests / "utest1.json"
            case.write_text(json.dumps({"input": ["apple"], "output": ["applehay"]}))
            config = {"challenge": "p01-level-01", "requiredUserTests": [str(case)]}
            state_file = root / "state.json"

            with patch.object(local_test_gate, "STATE_FILE", state_file):
                digest = local_test_gate.snapshot_digest(work, [case])
                local_test_gate.write_state({"challenge": config["challenge"],
                                             "digest": digest, "local_pass_for": 0})
                self.assertEqual(local_test_gate.consume_pass(work, config), (True, ""))
                self.assertFalse(local_test_gate.check_ready(work, config)[0])
                local_test_gate.write_state({"challenge": config["challenge"],
                                             "digest": digest, "tester_attempts": 1,
                                             "local_pass_for": 1})
                self.assertTrue(local_test_gate.check_ready(work, config)[0])
                source.write_text("int main(void) { return 1; }\n")
                self.assertFalse(local_test_gate.check_ready(work, config)[0])

    def test_case_change_and_symlink_invalidate_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.c").write_text("int main(void) { return 0; }\n")
            case = root / "utest.json"
            case.write_text('{"input":["a"],"output":["a"]}')
            first = local_test_gate.snapshot_digest(root, [case])
            case.write_text('{"input":["b"],"output":["b"]}')
            self.assertNotEqual(first, local_test_gate.snapshot_digest(root, [case]))
            (root / "linked.c").symlink_to(root / "main.c")
            with self.assertRaisesRegex(ValueError, "linked"):
                local_test_gate.snapshot_digest(root, [case])

    def test_fixture_change_invalidates_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.cpp").write_text("int main() { return 0; }\n")
            fixture = root / "sample.dat"
            fixture.write_text("first\n")
            first = local_test_gate.snapshot_digest(root, [])
            fixture.write_text("second\n")
            self.assertNotEqual(first, local_test_gate.snapshot_digest(root, []))

    def test_cpp_lab_requires_a_case_and_builds_with_gpp(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.cpp").write_text("int main() { return 0; }\n")
            tests = root / "user_tests"
            tests.mkdir()
            config = {"challenge": "lab-09", "requiredUserTests": [], "localTestMinCases": 1}
            state = root / "state.json"
            output = io.StringIO()
            with patch.object(local_test_gate, "STATE_FILE", state), \
                 patch.dict(sys.modules, {"tester_main": tester_main}), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(local_test_gate.run_local_tests(root, config), 1)
            self.assertIn("Create at least 1 JSON", output.getvalue())
            (tests / "own.json").write_text(json.dumps({"input": ["7"], "output": ["Double: 14"]}))

            def build(command, **_kwargs):
                (root / "main.bin").write_text("built")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(local_test_gate, "STATE_FILE", state), \
                 patch.dict(sys.modules, {"tester_main": tester_main}), \
                 patch.object(local_test_gate.subprocess, "run", side_effect=build) as run, \
                 patch.object(tester_main, "run_test", return_value=True):
                self.assertEqual(local_test_gate.run_local_tests(root, config), 0)
                self.assertTrue(local_test_gate.check_ready(root, config)[0])
            self.assertEqual(run.call_args.args[0][0], "/usr/bin/g++")

    def test_mud_uses_make_and_requires_distinct_cases(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.c").write_text("int main(void) { return 0; }\n")
            (root / "Makefile").write_text("all: main.bin\n")
            tests = root / "user_tests"
            tests.mkdir()
            case = {"input": ["q"], "output": ["roomMaxId=359"]}
            (tests / "one.json").write_text(json.dumps(case))
            (tests / "two.json").write_text(json.dumps(case))
            config = {"challenge": "p02-level-02", "requiredUserTests": [], "localTestMinCases": 2}
            output = io.StringIO()
            with patch.dict(sys.modules, {"tester_main": tester_main}), contextlib.redirect_stdout(output):
                self.assertEqual(local_test_gate.run_local_tests(root, config), 1)
            self.assertIn("different input", output.getvalue())
            (tests / "two.json").write_text(json.dumps({"input": ["quit"], "output": ["roomMaxId=359"]}))

            def build(command, **_kwargs):
                if command == ["make"]:
                    (root / "main.bin").write_text("built")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(local_test_gate, "STATE_FILE", root / "state.json"), \
                 patch.dict(sys.modules, {"tester_main": tester_main}), \
                 patch.object(local_test_gate.subprocess, "run", side_effect=build) as run, \
                 patch.object(tester_main, "run_test", return_value=True):
                self.assertEqual(local_test_gate.run_local_tests(root, config), 0)
            self.assertEqual([call.args[0] for call in run.call_args_list], [["make", "clean"], ["make"]])


if __name__ == "__main__":
    unittest.main()
