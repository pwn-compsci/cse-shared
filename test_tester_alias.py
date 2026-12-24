import json
from pathlib import Path
import subprocess
import tempfile
import unittest


class TesterAliasTest(unittest.TestCase):
    def test_exam_marker_sets_alias_independent_of_workspace_name(self):
        config = (Path(__file__).parent / "common/.bashrc.config.sh").read_text()
        start = config.index("# Use the same exam marker as .init")
        end = config.index("\nelse", start)
        alias_block = config[start:end] + "\nfi\ntype -t tester\n"
        with tempfile.TemporaryDirectory() as directory:
            level = Path(directory) / "level.json"
            shell = 'clevel_work_dir="$1"\nshopt -s expand_aliases\ntester() { :; }\n'
            shell += alias_block.replace("/challenge/.config/level.json", str(level))
            for metadata, workdir, expected in [
                ({"examLevel": "level-01-warmup-a", "is_practice_exam": True},
                 "/home/hacker/cse240/mastery-prac-01-warmup/level-01-warmup-a/01", "alias"),
                ({"examLevel": "exam-01"}, "/home/hacker/work/exam-01", "alias"),
                ({}, "/home/hacker/cse240/pex20/01", "alias"),
                ({}, "/home/hacker/cse240/classlab01/01", "function"),
            ]:
                with self.subTest(metadata=metadata, workdir=workdir):
                    level.write_text(json.dumps(metadata))
                    result = subprocess.run(["bash", "-ec", shell, "test", workdir],
                                            capture_output=True, check=True, text=True)
                    self.assertEqual(result.stdout.strip(), expected)
