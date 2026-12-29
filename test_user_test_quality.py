import json
from pathlib import Path
import tempfile
import unittest

from tester.local_test_gate import prepare_starter_cases
from tester.user_test_quality import case_signature, evaluate_suite


def match_output(expected, actual, unexpected, _mode):
    cursor = 0
    for value in expected:
        while cursor < len(actual) and value not in actual[cursor]:
            cursor += 1
        if cursor == len(actual):
            return {"passed": False}
        cursor += 1
    return {"passed": not any(value in line for value in unexpected for line in actual)}


class UserTestQualityTests(unittest.TestCase):
    def test_equivalent_world_runs_with_same_prediction_are_duplicates(self):
        first = {"name": "first", "args": [], "input": ["q"], "output": ["  Room  5 "]}
        second = {"name": "renamed", "args": ["./"], "input": "q\n", "output": ["room 5"]}
        self.assertEqual(case_signature(first, "/tmp/work", mud_world=True),
                         case_signature(second, "/tmp/work", mud_world=True))
        second["output"] = ["room 359"]
        self.assertNotEqual(case_signature(first, "/tmp/work", mud_world=True),
                            case_signature(second, "/tmp/work", mud_world=True))

    def test_guided_cases_must_contribute_distinct_behaviors(self):
        checks = [{"name": "item", "removeLines": r"^item"},
                  {"name": "room", "removeLines": r"^room"}]
        reference = "item one\nroom five\n"
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.json"
            second = Path(directory) / "second.json"
            first.write_text(json.dumps({"output": ["item one", "room five"]}))
            second.write_text(json.dumps({"output": ["room five"]}))
            run = lambda _path, _case: reference
            passed, message = evaluate_suite([first, second], checks, run, match_output,
                                             required_paths=[first, second])
            self.assertFalse(passed)
            self.assertIn("repeats behavior", message)
            first.write_text(json.dumps({"output": ["item one"]}))
            self.assertTrue(evaluate_suite([first, second], checks, run, match_output,
                                           required_paths=[first, second])[0])

    def test_suite_checks_reference_and_two_faults(self):
        checks = [{"name": "pickup", "removeLines": r"^picked up"},
                  {"name": "inventory", "removeLines": r"^\[5\]"}]
        reference = "roomMaxId=359\npicked up sword\n[5] sword\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "first.json"
            path.write_text(json.dumps({"input": ["get", "i"], "output": ["roomMaxId=359"]}))
            run = lambda _path, _case: reference
            passed, message = evaluate_suite([path], checks, run, match_output)
            self.assertFalse(passed)
            self.assertIn("pickup", message)
            self.assertIn("'input' list", message)
            self.assertIn("'output' list", message)
            path.write_text(json.dumps({"input": ["get", "i"], "output": ["picked up sword", "[5] sword"]}))
            self.assertTrue(evaluate_suite([path], checks, run, match_output)[0])
            path.write_text(json.dumps({"input": ["get", "i"], "output": ["wrong prediction"]}))
            passed, message = evaluate_suite([path], checks, run, match_output)
            self.assertFalse(passed)
            self.assertIn("correct model", message)

    def test_fault_after_drop_cannot_be_caught_by_starting_item(self):
        checks = [{"name": "dropped item", "removeLines": r"^You see sword$",
                   "afterLine": r"^Drop item:"}]
        reference = "You see sword\npicked up sword\nDrop item:\nYou see sword\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "drop.json"
            run = lambda _path, _case: reference
            path.write_text(json.dumps({"output": ["You see sword"]}))
            self.assertFalse(evaluate_suite([path], checks, run, match_output)[0])
            path.write_text(json.dumps({"output": ["picked up sword", "You see sword"]}))
            self.assertTrue(evaluate_suite([path], checks, run, match_output)[0])

    def test_missing_starter_is_copied_without_replacing_student_edit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / "template"
            template.mkdir()
            starter = template / "first.json"
            starter.write_text('{"output":["placeholder"]}')
            work = root / "work"
            work.mkdir()
            destination = work / "user_tests/first.json"
            config = {"requiredUserTests": [str(destination)]}
            prepare_starter_cases(work, config, template)
            self.assertEqual(destination.read_text(), starter.read_text())
            destination.write_text('{"output":["my prediction"]}')
            prepare_starter_cases(work, config, template)
            self.assertIn("my prediction", destination.read_text())


if __name__ == "__main__":
    unittest.main()
