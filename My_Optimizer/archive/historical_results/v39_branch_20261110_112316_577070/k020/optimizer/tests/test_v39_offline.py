"""版本39的目标系数和平均方式契约；不启动求解器。"""
import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'core')]
import branch_predictor as bp
import network_contract as nc
import config
import pipeline_v39_experiments as experiments


class Version39Offline(unittest.TestCase):
    def test_branch_harmonic_weight_scales_only_harmonic_cost(self):
        target = [dict(freq_ghz=3.3, region=[[20, 0]])]
        sp = {3.3: (0j, .2+0j, .2+0j, 0j)}
        scores = []
        for k in ('.04', '.10', '.20'):
            with patch.dict('os.environ', {'MY_OPT_BRANCH_HARMONIC_K': k}), \
                 patch.object(bp, 'extract_branch_probe_2port_s_parameters', return_value=(sp, .01)):
                result = bp.search_optimal_branch_dimensions(None, 'out', 'tap', target,
                    w_candidates=[1.0], l_range=(4, 4), l_steps=1, harmonic_target={3.3: [[5, 10]]})
            scores.append(result['score_breakdown'])
            self.assertEqual(result['effective_harmonic_weight'], float(k))
        self.assertAlmostEqual(scores[0]['fundamental'], scores[2]['fundamental'])
        self.assertAlmostEqual(scores[1]['harmonic'] / scores[0]['harmonic'], 2.5)
        self.assertAlmostEqual(scores[2]['harmonic'] / scores[0]['harmonic'], 5.0)

    def test_cma_average_modes(self):
        points = {f: {'pae': v, 'pout': 41, 'pdc': 20, 'gain': 11, 'pin_accepted_w': 1}
                  for f, v in zip(config.target_freqs(), [10, 20, 30, 40, 100])}
        with patch.object(config, 'CMA_PAE_AVERAGING', 'arithmetic'):
            arithmetic = nc.hb_metrics(points)['pae_mean']
        with patch.object(config, 'CMA_PAE_AVERAGING', 'trapezoidal'):
            trapezoidal = nc.hb_metrics(points)['pae_mean']
        self.assertAlmostEqual(arithmetic, 40)
        self.assertAlmostEqual(trapezoidal, 36.25)

    def test_two_branch_groups_start_before_either_is_polled(self):
        launched = []
        snapshot = {name: {'semantic_sha256': name} for name in experiments.TARGETS}

        class Process:
            def __init__(self, cmd, **kwargs):
                self.pid = len(launched) + 1
                launched.append((cmd, kwargs))

            def poll(self):
                self_test.assertEqual(len(launched), 2)
                return 0

        self_test = self
        def fake_clone(destination):
            destination.mkdir(parents=True)

        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(experiments, 'clone', side_effect=fake_clone), \
             patch.object(experiments, 'target_snapshot', return_value=snapshot), \
             patch.object(experiments.subprocess, 'Popen', side_effect=Process):
            root = Path(tmp)
            experiments.run_branch(root)
            records = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual([item[1]['env']['MY_OPT_BRANCH_HARMONIC_K'] for item in launched], ['0.10', '0.20'])
        self.assertNotEqual(launched[0][1]['cwd'], launched[1][1]['cwd'])
        self.assertEqual([records[n]['state'] for n in ('k010', 'k020')], ['done', 'done'])

    def test_failed_group_does_not_stop_other_group(self):
        snapshot = {name: {'semantic_sha256': name} for name in experiments.TARGETS}
        class Process:
            def __init__(self, cmd, **kwargs):
                self.pid = 1 if kwargs['env']['MY_OPT_BRANCH_HARMONIC_K'] == '0.10' else 2
            def poll(self):
                return 1 if self.pid == 1 else 0
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(experiments, 'clone', side_effect=lambda p: p.mkdir(parents=True)), \
             patch.object(experiments, 'target_snapshot', return_value=snapshot), \
             patch.object(experiments.subprocess, 'Popen', side_effect=Process):
            root = Path(tmp)
            with self.assertRaises(RuntimeError):
                experiments.run_branch(root)
            records = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(records['k010']['state'], 'failed')
        self.assertEqual(records['k020']['state'], 'done')


if __name__ == '__main__':
    unittest.main()
