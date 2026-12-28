import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tester import local_test_gate


class LocalTestGateTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
