"""版本33无外部求解器的支路定位与预算回归。"""
import sys
import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core')]
import config
from ads_simulator import set_passive_budget
from branch_localizer import branch_candidates
from circuit_graph import create_3port_input_skeleton,create_3port_skeleton
from physics_guided_operators import op_seed_gate_bias_ladder,op_seed_output_bias_ladder
from target_guard import scan_evidence,verified_fine_samples
from passive_growth_operators import split_trunk,attach_stepped_stub


class LocalizerTest(unittest.TestCase):
    def test_point_reuse_rejects_missing_or_changed_raw_sample(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'samples.json'
            samples=[dict(phase='fine',r=r,x=x,success=True) for r in (2,2.5) for x in (0,.5)]
            path.write_text(json.dumps(samples),encoding='utf8')
            evidence=scan_evidence(path)
            self.assertEqual(len(verified_fine_samples(path,evidence)),4)
            path.write_text(json.dumps(samples[:-1]),encoding='utf8')
            with self.assertRaises(ValueError): verified_fine_samples(path,evidence)
            with self.assertRaises(ValueError): verified_fine_samples(path,scan_evidence(path))

    @patch('target_guard.ensure_target', return_value=[dict(freq_ghz=3.3,region=[dict(r=50,x=0)])])
    @patch('branch_localizer.search_optimal_branch_dimensions', return_value=dict(
        w_stub=1.5,l_stub=5.0,predicted_max_distance=.1,predicted_points=[],
        numeric_search_count=0,probe_time_sec=0,search_time_sec=0))
    def test_both_sides_generate_all_declared_positions(self, _probe, _target):
        for role in ('in','out'):
            with self.subTest(role=role):
                graph=create_3port_input_skeleton(False) if role=='in' else create_3port_skeleton(False)
                (op_seed_gate_bias_ladder if role=='in' else op_seed_output_bias_ladder)(graph)
                size=float(graph.components['TL_main'].params['L'])
                class Evaluator:
                    def evaluate(self,trial):
                        roots=[c for c in trial.components if any(k in c for k in ('sis_root', 'sis_stub'))]
                        split=[c for c in trial.components if c.startswith('TL_split')]
                        distance=1.0
                        if roots and split:
                            part=float(trial.components['TL_main'].params['L'])
                            # 输出参考面与输入参考面的微带端序相反。
                            x=part if role=='out' else size-part
                            distance=abs(x/size-.25)
                        return dict(dc_connected=True,dc_feed_resistance_ohm=0,isolation_db=-30,
                                    max_distance=distance,mean_distance=distance,min_matched_transfer_db=-1)
                baseline=dict(harmonic_response=[dict(freq_ghz=6.6,z_actual=[20,10])])
                events=[];set_passive_budget(100)
                try:
                    with patch('branch_localizer.prepare_geometry_seed'),patch('branch_localizer.validate_geometry'):
                        result=list(branch_candidates(graph,role,1,['TL_main'],Evaluator(),baseline,
                                                      lambda a,b: True,events.append))
                finally:
                    set_passive_budget(None)
                internal=[r for r in result if r['location']=='internal']
                self.assertEqual(len(internal),len(config.PASSIVE_BRANCH_SPLIT_FRACTIONS))
                self.assertEqual([round(r['position']/size,6) for r in internal],
                                 [round(f,6) for f in config.PASSIVE_BRANCH_SPLIT_FRACTIONS])
                extensions=0 if role=='in' else len(config.PASSIVE_BRANCH_EXTENSION_FRACTIONS)
                self.assertEqual(len([r for r in result if r['location']=='extension']),extensions)

    @patch('target_guard.ensure_target', return_value=[dict(freq_ghz=3.3,region=[dict(r=50,x=0)])])
    @patch('branch_localizer.search_optimal_branch_dimensions', return_value=dict(
        w_stub=1.5,l_stub=5.0,predicted_max_distance=.1,predicted_points=[],
        numeric_search_count=0,probe_time_sec=0,search_time_sec=0))
    def test_new_branch_keeps_existing_branch(self, _probe, _target):
        graph=create_3port_skeleton(False);op_seed_output_bias_ladder(graph)
        node,tail=split_trunk(graph,'TL_main',.5,1)
        original,_=attach_stepped_stub(graph,node,1)
        class Evaluator:
            def evaluate(self,trial):
                roots=[c for c in trial.components if any(k in c for k in ('sis_root', 'sis_stub'))]
                distance=.1 if len(roots)>1 else .5
                return dict(dc_connected=True,dc_feed_resistance_ohm=0,isolation_db=-30,
                            max_distance=distance,mean_distance=distance,min_matched_transfer_db=-1)
        baseline=dict(harmonic_response=[dict(freq_ghz=6.6,z_actual=[20,10])])
        set_passive_budget(100)
        try:
            with patch('branch_localizer.prepare_geometry_seed'),patch('branch_localizer.validate_geometry'):
                result=list(branch_candidates(graph,'out',2,['TL_main',tail],Evaluator(),baseline,
                                              lambda a,b: True,lambda e:None))
        finally:
            set_passive_budget(None)
        self.assertTrue(result)
        cross = [r for r in result if r['location']=='cross_junction']
        self.assertEqual(len(cross), 1)
        self.assertEqual(cross[0]['side'], -graph.components[original].params['layout_side'])
        internal=[r for r in result if r['location']=='internal']
        self.assertEqual({r['component'] for r in internal},{'TL_main',tail})
        for cid in ('TL_main',tail):
            self.assertEqual([round(r['fraction'],6) for r in internal if r['component']==cid],
                             [.333333,.5,.666667])
        self.assertEqual(sum(r['location']=='extension' for r in result),len(config.PASSIVE_BRANCH_EXTENSION_FRACTIONS))
        for candidate in result:
            self.assertIn(original,candidate['graph'].components)
            self.assertEqual(len([c for c in candidate['graph'].components if any(k in c for k in ('sis_root', 'sis_stub'))]),2)


if __name__=='__main__': unittest.main()
