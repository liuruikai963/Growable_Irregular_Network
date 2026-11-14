"""测试阶段接力 CMA 的离线检查；不调用 ADS。"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'core')]
import pipeline_test_cma as cma
import pipeline_launch


class TestCmaHandoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        source = ROOT / 'results' / 'test_stage'
        for folder, files in {
            '01_output_network': ('best_3port_circuit.net', 'output_summary.json'),
            '02_input_network': ('best_input_circuit.net', 'input_summary.json'),
            '03_joint_evaluation': ('joint_eval_summary.json',),
        }.items():
            (self.root / folder).mkdir()
            for name in files:
                shutil.copy2(source / folder / name, self.root / folder / name)

    def test_selected_baseline_is_valid_even_if_not_all_goals_pass(self):
        nets, _, hb = cma.validate_baseline(self.root)
        self.assertEqual(set(nets), {'in', 'out'})
        self.assertFalse(hb['performance_pass'])

    def test_changed_netlist_is_rejected(self):
        path = self.root / '01_output_network' / 'best_3port_circuit.net'
        path.write_bytes(path.read_bytes() + b'\n; tamper')
        with self.assertRaisesRegex(ValueError, '哈希'):
            cma.validate_baseline(self.root)

    def test_wrong_hb_provenance_is_rejected(self):
        path = self.root / '03_joint_evaluation' / 'joint_eval_summary.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['provenance']['netlists'] = {'other.net': 'bad'}
        path.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '网表'):
            cma.validate_baseline(self.root)

    def test_wrong_frequency_is_rejected(self):
        path = self.root / '02_input_network' / 'input_summary.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['provenance']['freqs_ghz'] = [1.0]
        path.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'freqs_ghz'):
            cma.validate_baseline(self.root)

    def test_handoff_freezes_inputs_and_writes_isolated_result(self):
        nets, hb_path, hb = cma.validate_baseline(self.root)
        launched = []
        class Process:
            def __init__(self, cmd, **kwargs):
                self.pid = len(launched) + 1
                launched.append((cmd, kwargs))
                out = Path(cmd[cmd.index('--out-dir') + 1])
                (out / 'joint_eval_summary.json').write_text(json.dumps({
                    'execution_complete': True, 'solver_valid': True, 'geometry_valid': True,
                    'winner_track': 'Track A (CMA-ES)', 'performance_pass': False,
                    'cma_min_gain_db': float(kwargs['env']['MY_OPT_CMA_MIN_GAIN_DB']),
                    'cma_pae_average_mode': kwargs['env']['MY_OPT_CMA_PAE_AVERAGING']}), encoding='utf-8')
            def poll(self):
                self_test.assertEqual(len(launched), 4)
                return 0
        self_test = self
        with patch.object(cma, 'TEST_ROOT', self.root), \
             patch.object(cma, 'validate_baseline', return_value=(nets, hb_path, hb)), \
             patch.object(cma, 'clone', side_effect=lambda p: p.mkdir(parents=True)), \
             patch('core.license_manager.ensure_license'), \
             patch.object(cma.subprocess, 'Popen', side_effect=Process):
            run = cma.run_test_cma('v39')
        manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['state'], 'done')
        self.assertEqual([(float(x[1]['env']['MY_OPT_CMA_MIN_GAIN_DB']), x[1]['env']['MY_OPT_CMA_PAE_AVERAGING']) for x in launched],
                         [(11.0, 'trapezoidal'), (11.0, 'arithmetic'), (10.5, 'trapezoidal'), (10.5, 'arithmetic')])
        self.assertEqual(len({x[1]['cwd'] for x in launched}), 4)
        self.assertTrue(all(manifest['groups'][name]['state'] == 'done' for name in ('A','B','C','D')))
        for role in ('in', 'out'):
            self.assertEqual(cma.sha(Path(manifest['networks'][role]['frozen'])), nets[role]['sha256'])
        self.assertTrue((self.root / '04_cma_optimization' / 'latest.json').is_file())

    def test_preflight_failure_is_recorded(self):
        with patch.object(cma, 'TEST_ROOT', self.root), \
             patch.object(cma, 'validate_baseline', side_effect=ValueError('网表不一致')):
            with self.assertRaisesRegex(ValueError, '网表不一致'):
                cma.run_test_cma()
        manifests = list((self.root / '04_cma_optimization').glob('run_*/manifest.json'))
        self.assertEqual(len(manifests), 1)
        record = json.loads(manifests[0].read_text(encoding='utf-8'))
        self.assertEqual(record['state'], 'failed')
        self.assertIn('网表不一致', record['error'])

    def test_one_group_failure_preserves_other_groups(self):
        nets, hb_path, hb = cma.validate_baseline(self.root)
        launched = []
        class Process:
            def __init__(self, cmd, **kwargs):
                self.pid = len(launched) + 1
                launched.append(self.pid)
                out = Path(cmd[cmd.index('--out-dir') + 1])
                (out / 'joint_eval_summary.json').write_text(json.dumps({
                    'execution_complete': True, 'solver_valid': True, 'geometry_valid': True,
                    'winner_track': 'Track A (CMA-ES)', 'performance_pass': False,
                    'cma_min_gain_db': float(kwargs['env']['MY_OPT_CMA_MIN_GAIN_DB']),
                    'cma_pae_average_mode': kwargs['env']['MY_OPT_CMA_PAE_AVERAGING']}), encoding='utf-8')
            def poll(self): return 1 if self.pid == 2 else 0
        with patch.object(cma, 'TEST_ROOT', self.root), \
             patch.object(cma, 'validate_baseline', return_value=(nets, hb_path, hb)), \
             patch.object(cma, 'clone', side_effect=lambda p: p.mkdir(parents=True)), \
             patch('core.license_manager.ensure_license'), \
             patch.object(cma.subprocess, 'Popen', side_effect=Process):
            with self.assertRaisesRegex(RuntimeError, 'B'):
                cma.run_test_cma('v39')
        record = json.loads(next((self.root / '04_cma_optimization').glob('run_*/manifest.json')).read_text(encoding='utf-8'))
        self.assertEqual([record['groups'][n]['state'] for n in ('A','B','C','D')], ['done','failed','done','done'])

    def test_launcher_dispatches_only_to_independent_cma(self):
        with patch.object(sys, 'argv', ['pipeline_launch.py', '--test-cma']), \
             patch.object(cma, 'run_test_cma') as run, \
             patch.object(pipeline_launch, '_archive_existing_results') as archive:
            self.assertEqual(pipeline_launch.main(), 0)
        run.assert_called_once()
        archive.assert_not_called()


if __name__ == '__main__':
    unittest.main()
