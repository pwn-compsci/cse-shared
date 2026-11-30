import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
import sys
from unittest.mock import Mock,patch

spec=importlib.util.spec_from_file_location('test_progress_helper',Path(__file__).parent/'tester/practice_progress.py')
progress=importlib.util.module_from_spec(spec);spec.loader.exec_module(progress)
CONFIG={'is_practice_exam':True,'module':'mastery-practice','challenge':'level-01-warmup',
        'practice_progress':{'course_id':1500000000,'dojo':'cse240-dev~5f62d0b8'}}
IDENTITY=dict(course_id=1500000000,dojo='cse240-dev~5f62d0b8',module='mastery-practice',challenge='level-01-warmup',pwn_college_id='777')

class ProgressTests(unittest.TestCase):
    def test_packaged_web_loads_reporter_from_challenge_bin(self):
        root = Path(__file__).parent
        web = root / 'exam_common/web'
        self.assertFalse((web / 'practice_progress.py').is_symlink())
        self.assertFalse((root / 'common/web/practice_progress.py').is_symlink())
        with patch.object(sys, 'path', [str(web), *sys.path]):
            from practice_variants import remote_progress_start
        with tempfile.TemporaryDirectory() as directory:
            challenge = Path(directory)
            (challenge / 'bin').mkdir()
            reporter = challenge / 'bin/practice_progress.py'
            reporter.write_text("def remote_start(config, variants, attempt, entry, override):\n"
                                "    return variants[1] if attempt == 'two' else None\n")
            self.assertEqual(remote_progress_start(CONFIG, ['a', 'b'], 'two', {}, '', challenge), 'b')
            self.assertIsNone(remote_progress_start({}, ['a', 'b'], 'two', {}, '', challenge))

    def test_no_opt_in_has_no_network_or_file_effects(self):
        sender=Mock()
        self.assertIsNone(progress.remote_start({'is_practice_exam':True},['a'],'one',{},sender=sender))
        self.assertIsNone(progress.record_run({},1,0,1,True,sender=sender))
        sender.assert_not_called()
        config=dict(CONFIG,is_practice_exam=False)
        self.assertFalse(progress.enabled(config),'Real exam configuration cannot opt into practice')

    def test_start_passes_catalog_and_prior_encounters_without_changing_regular_selection(self):
        sender=Mock(return_value={'variant':'b'})
        with patch.object(progress,'identity',return_value=IDENTITY):
            self.assertEqual(progress.remote_start(CONFIG,['a','b'],'one',{'encountered':['a'],'last':'a'},sender=sender),'b')
        action,payload=sender.call_args.args
        self.assertEqual(action,'start');self.assertEqual(payload['encountered'],['a'])
        sender.side_effect=OSError('offline')
        with patch.object(progress,'identity',return_value=IDENTITY):
            self.assertIsNone(progress.remote_start(CONFIG,['a'],'two',{},sender=sender))

    @unittest.skipUnless(os.geteuid()==0,'Persistent spool requires root ownership')
    def test_structured_spool_retains_variant_counts_scope_and_retries_same_run_id(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);runtime=root/'runtime.json';runtime.write_text(json.dumps({'attempt_id':'startup-1','current':'b'}))
            with patch.object(progress,'identity',return_value=IDENTITY):
                offline=Mock(side_effect=OSError('offline'))
                first=progress.record_run(CONFIG,5,0,6,True,home=root,runtime=runtime,sender=offline)
                self.assertIsNotNone(first)
                online=Mock(return_value={'status':'success'})
                second=progress.record_run(CONFIG,6,0,6,True,home=root,runtime=runtime,sender=online)
            payloads=[call.args[1] for call in online.call_args_list]
            self.assertEqual([p['run_id'] for p in payloads],[first,second])
            self.assertEqual(payloads[0]['variant'],'b');self.assertEqual(payloads[0]['passed'],5);self.assertEqual(payloads[0]['expected'],6)
            with sqlite3.connect(root/'.vscode/practice-progress/results.sqlite3') as conn:
                self.assertEqual(conn.execute('SELECT sent FROM runs').fetchall(),[(1,),(1,)])

if __name__=='__main__':unittest.main()
