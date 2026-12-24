"""The exam setup and editor autoload must choose the same workspace file."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).parent


class PracticeWorkspaceNameTests(unittest.TestCase):
    def test_setup_and_autoload_use_challenge_name_for_practice_exam(self):
        setup = (ROOT / 'common/.examsetup').read_text()
        init = (ROOT / 'common/.init').read_text()
        setup_start = setup.index("if jq -e '(.practice_exam // false)",
                                  setup.index('setting up coder_workspace_file'))
        setup_choice = setup[setup_start:setup.index('\nfi', setup_start) + 3]
        init_start = init.index("if jq -e '(.practice_exam // false)",
                                init.index('# if we have hw_id'))
        init_choice = init[init_start:init.index('\n        fi', init_start) + 11]

        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            config = workdir / 'level.json'
            (workdir / '03').mkdir()
            practice_name = 'level-06-rehearsal-f.code-workspace'
            project_name = 'proj-23-03.code-workspace'
            for name in (practice_name, project_name):
                (workdir / name).touch()

            env = os.environ.copy()
            env.update(hwdir=directory, clevel_work_dir=str(workdir / '03'),
                       course_home=directory, course_code='cse240',
                       module='mastery-prac-06-rehearsal',
                       challenge='level-06-rehearsal-f', hw_id='23', level='03')
            for practice, expected in ((True, practice_name), (False, project_name)):
                with self.subTest(practice=practice):
                    config.write_text(json.dumps({'is_practice_exam': practice}))
                    for choice, variable in ((setup_choice, 'coder_workspace_file'),
                                             (init_choice, 'wsname')):
                        script = choice.replace('/challenge/.config/level.json', str(config))
                        script += '\nprintf "%s" "$' + variable + '"\n'
                        result = subprocess.run(['bash', '-c', script], env=env,
                                                text=True, capture_output=True, check=True)
                        self.assertEqual(result.stdout, str(workdir / expected))


if __name__ == '__main__':
    unittest.main()
