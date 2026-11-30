"""Version 40 Smith trajectory, replay gate and passive-stop tests without ADS."""
import json
import math
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'core')]

import config
import passive_growth as growth
from microstrip import lambda_g_mm, z0_from_w
from physical_growth_dispatch import line_tracks, track_points
from target_guard import region_distance
from trunk_predictor import search_first_trunk_dimensions, search_optimal_trunk_dimensions
from branch_predictor import search_optimal_branch_dimensions
from circuit_graph import add_fixed_interfaces, create_3port_skeleton


class Version40Smith(unittest.TestCase):
    def setUp(self):
        self.freqs = (2.6, 2.95, 3.3, 3.65, 4.)
        self.target = [dict(freq_ghz=f, region=[[18, 8], [20, 7], [19, 6]]) for f in self.freqs]
        self.s = {f: (.12+.08j, .52-.2j, .52-.2j, .18-.12j) for f in self.freqs}

    def test_mobius_prediction_matches_independent_impedance_formula(self):
        loads = {f: 47-6j for f in self.freqs}
        for terminal in (None, loads):
            width, length = 1.8, 6.7
            actual = track_points(line_tracks(width, self.target, self.s, terminal), length, self.target)
            for row in actual:
                f = row['freq_ghz']
                z0 = z0_from_w(width)
                tan = math.tan(2*math.pi*length/lambda_g_mm(f,width))
                zin = z0*(loads[f]+1j*z0*tan)/(z0+1j*loads[f]*tan) if terminal else -1j*z0/tan
                gamma = (zin-50)/(zin+50)
                a,b,c,d = self.s[f]
                g = a + b*c*gamma/(1-d*gamma)
                self.assertAlmostEqual(abs(complex(*row['z_predicted']) - 50*(1+g)/(1-g)), 0, places=10)

    def test_actual_grid_api_replays_then_prunes_same_dimensions(self):
        for label, search in (
            ('extended_trunk', lambda **kw: search_optimal_trunk_dimensions(self.s, self.target, 1, 1, **kw)),
            ('branch', lambda **kw: search_optimal_branch_dimensions(None, 'out', 'tap', self.target, **kw)),
        ):
            with self.subTest(family=label), patch('branch_predictor.extract_branch_probe_2port_s_parameters',
                                                   return_value=(self.s, .01)):
                checks, events = {}, []
                original = search()
                ordered = search(checks={label:False})
                first = search(checks=checks, on_event=events.append)
                screened = search(checks=checks)
                x = ('best_w','best_l') if label=='extended_trunk' else ('w_stub','l_stub')
                for item in (ordered, first, screened):
                    self.assertEqual([item[k] for k in x], [original[k] for k in x])
                    self.assertEqual(item['predicted_max_distance'], original['predicted_max_distance'])
                self.assertEqual(first['grid_points'], first['numeric_search_count'])
                self.assertTrue(checks[label])
                self.assertTrue(any(e['action']=='smith_replay' and e['matched'] for e in events))
                self.assertLess(screened['numeric_search_count'], original['numeric_search_count'])
                self.assertEqual(screened['numeric_search_count']+screened['pruned_grid_points'],
                                 original['grid_points'])

    def test_seed_reuses_proof_only_for_same_probe_and_target(self):
        graph = add_fixed_interfaces(create_3port_skeleton(False), 'out')
        result = SimpleNamespace(success=True, freqs_ghz=self.freqs, s11_complex=[.2-.15j]*5)
        simulator = SimpleNamespace(simulate=lambda *_a, **_kw: result)
        with TemporaryDirectory() as tmp:
            proof = Path(tmp)/'proof'
            first = search_first_trunk_dimensions(graph, 'out', self.target, simulator, checks={}, replay_path=proof)
            second = search_first_trunk_dimensions(graph, 'out', self.target, simulator, checks={}, replay_path=proof)
            self.assertTrue(proof.is_file())
            self.assertLess(second['numeric_search_count'], first['numeric_search_count'])
            self.assertEqual((first['best_w'],first['best_l']), (second['best_w'],second['best_l']))
            result.s11_complex = [.205-.15j]*5
            changed = search_first_trunk_dimensions(graph,'out',self.target,simulator,checks={},replay_path=proof)
            self.assertEqual(changed['numeric_search_count'], changed['grid_points'])

    def test_probe_failure_is_not_replaced_with_default_dimensions(self):
        graph = add_fixed_interfaces(create_3port_skeleton(False), 'out')
        failed = RuntimeError('original probe error')
        from physics_guided_operators import op_grow_forward_q_contour
        with patch('trunk_predictor.extract_trunk_2port_s_parameters', side_effect=failed):
            with self.assertRaises(RuntimeError) as exc:
                op_grow_forward_q_contour(graph, local_max_evals=12, defer_refine=True, target_points=self.target)
        self.assertIs(exc.exception, failed)

    def test_round_prioritizes_direction_and_reports_no_legal_candidate(self):
        target = [dict(freq_ghz=3.3, region=[[20,0]])]

        def points(z, field):
            return [dict(freq_ghz=3.3, distance=region_distance(z,target[0]['region']), **{field:[z.real,z.imag]})]

        class Evaluator:
            target_sim = SimpleNamespace(simulate=lambda *_a, **_kw:
                SimpleNamespace(success=True, freqs_ghz=[3.3], s11_complex=[.15+0j]))

            def evaluate(self, graph):
                response = points(30+0j,'z_actual')
                return dict(response=dict(points=response), max_distance=.2, mean_distance=.2,
                            normalized_excess=1, dc_connected=True, dc_feed_resistance_ohm=.1,
                            min_matched_transfer_db=-.4, isolation_db=-19)

        evaluator = Evaluator()

        def trunk(graph, *, growth_report, **_):
            growth_report.update(seed=dict(predicted_points=points(50+0j,'z_predicted'), search_elapsed_sec=0),
                                 component_id='TL_main', component_ids=['TL_main'], probe_sec=0, probe_calls=1)
            return True, 'trunk'

        def branch(graph, *_args, **_kw):
            prediction = points(20+0j,'z_predicted')
            yield dict(candidate_id='branch', ids=['TL_main'], graph=graph.clone(), location='internal',
                       position=2, component='TL_main', fraction=.5, offset_length=None, side=-1,
                       predicted_dimensions=dict(w_stub=1,l_stub=4), predicted_max_distance=0,
                       predicted_points=prediction, started=0)

        def bias(graph, *_):
            return graph, evaluator.evaluate(graph), []

        events = []
        with patch.object(config,'PASSIVE_GROWTH_MAX_STEPS',1), patch.object(growth,'op_grow_forward_q_contour',trunk), \
             patch('branch_localizer.branch_candidates',branch), patch('bias_growth.grow_bias',bias), \
             patch.object(growth,'refine_complete_network',return_value=.2):
            beam, _, stop, _ = growth.grow('out',target,evaluator,events.append)
            screened = []
            growth.grow('out',target,evaluator,screened.append,direction_calibration={'trunk':.01,'branch':.01})
        self.assertEqual(beam, [])
        self.assertEqual(stop, 'no_legal_candidate')
        actual_order = [e['candidate_action'] for e in events if e['action']=='candidate_ads_start']
        self.assertEqual(actual_order, ['branch','trunk'])
        self.assertEqual([e['candidate_action'] for e in screened if e['action']=='candidate_ads_start'], ['branch'])
        [skipped] = [e for e in screened if e.get('status')=='skipped_direction']
        self.assertEqual(skipped['candidate_action'],'trunk')
        self.assertFalse(skipped['full_ads'])
        [seed] = [e for e in screened if e['action']=='seed_search']
        self.assertEqual(seed['ads_response']['points'][0]['freq_ghz'],3.3)
        self.assertIn('z_actual',seed['ads_response']['points'][0])
        self.assertTrue(any(e.get('status')=='no_legal_candidate' for e in events))
        self.assertFalse(any(e.get('selected') for e in events))

    def test_cma_baseline_error_keeps_shared_run_id_without_starting_strategy(self):
        import pipeline_stage3_joint as joint
        fields = dict(var_meta=[],x0=[],lb=[],ub=[],stds=[],n_vars=0,in_mlins=[],out_mlins=[])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            initial = path/'input.net'
            initial.write_text('mock', encoding='utf8')
            with patch.object(joint,'ensure_license'), patch.object(joint,'_build_tunable_interface',return_value=fields), \
                 patch.object(joint,'_eval_joint_circuit',side_effect=RuntimeError('initial HB failed')), \
                 patch.dict('os.environ',{'MY_OPT_RUN_ID':'parallel_run'}), \
                 patch.object(joint.cma,'CMAEvolutionStrategy') as strategy:
                with self.assertRaisesRegex(RuntimeError, 'initial HB failed'):
                    joint.run_track_a_cmaes(initial,initial,path,max_iters=1)
            state = json.loads((path/'cma_status.json').read_text(encoding='utf8'))
            self.assertEqual((state['state'],state['phase'],state['pipeline_run_id']),
                             ('PAUSED','baseline','parallel_run'))
            strategy.assert_not_called()

    def test_failed_round_produces_diagnostic_without_a_netlist(self):
        with TemporaryDirectory() as tmp, patch('target_guard.ensure_target',return_value=self.target), \
             patch.object(growth,'grow',return_value=([],[],'no_legal_candidate',{})):
            with self.assertRaisesRegex(RuntimeError, '没找到合格候选'):
                growth.run_stage('out',tmp,version='v40')
            report = json.loads((Path(tmp)/'output_summary.json').read_text(encoding='utf8'))
            self.assertEqual(report['stop_reason'], 'no_legal_candidate')
            self.assertEqual(report['state'], 'PAUSED')
            self.assertEqual(report['candidates'], [])
            self.assertFalse(list(Path(tmp).glob('*.net')))


if __name__ == '__main__':
    unittest.main()
