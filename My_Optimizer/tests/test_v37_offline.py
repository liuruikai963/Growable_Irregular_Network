"""版本37离线契约：不调用 ADS、HFSS 或训练。"""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'core')]

import config
import bias_growth
from circuit_graph import create_3port_skeleton,add_fixed_interfaces
from passive_growth import choose_candidates
from trunk_predictor import search_optimal_trunk_dimensions


def metric(isolation):
    return dict(dc_connected=True, dc_feed_resistance_ohm=.01, isolation_db=isolation,
                max_distance=.2, mean_distance=.1, min_matched_transfer_db=-.1)


class Evaluator:
    def evaluate(self, graph):
        n = sum(c.comp_type == 'TL' and 'bias' in k and not c.params.get('interface_role') for k,c in graph.components.items())
        return metric(-27 if n == 2 else -19)


class Version37Offline(unittest.TestCase):
    def setUp(self):
        self.target = [dict(freq_ghz=f, region=[dict(r=20, x=0)]) for f in (2.6,2.95,3.3,3.65,4.0)]

    def test_first_trunk_search_changes_with_target(self):
        identity={round(p['freq_ghz'],2):(0j,1+0j,1+0j,0j) for p in self.target}
        a=search_optimal_trunk_dimensions(identity,self.target,1,1)
        target=[dict(freq_ghz=p['freq_ghz'],region=[dict(r=40,x=10)]) for p in self.target]
        b=search_optimal_trunk_dimensions(identity,target,1,1)
        self.assertEqual(a['numeric_search_count'],323)
        self.assertNotEqual((a['best_w'],a['best_l']),(b['best_w'],b['best_l']))

    def test_branch_log_compares_same_plane_and_serializes(self):
        import json
        from passive_growth import branch_response_comparison
        for role, ref, key in (('in','gate_after_stabilizer','z_source'),('out','output_network_drain_port','z_actual')):
            before = {'response':{'points':[{'freq_ghz':3.3,key:[10,2],'distance':.3}]},
                      'harmonic_response':[{'freq_ghz':6.6,key:[2,8]}]}
            after = {'response':{'points':[{'freq_ghz':3.3,key:[12,1],'distance':.1}]},
                     'harmonic_response':[{'freq_ghz':6.6,key:[4,3]}]}
            if role == 'in':
                before['response']['reference_plane'] = after['response']['reference_plane'] = ref
            result = branch_response_comparison(role,before,after)
            self.assertEqual(result['reference_plane'],ref)
            self.assertAlmostEqual(result['fundamental'][0]['delta_distance'],-.2)
            self.assertEqual(result['second_harmonic'][0]['delta_ohm'],[2,-5])
            json.dumps(result,allow_nan=False)

    def test_branch_scan_records_score_components_without_changing_score(self):
        import branch_predictor as bp
        target = [dict(freq_ghz=3.3,region=[[20,0]])]
        sp = {3.3:(0j,.2+0j,.2+0j,0j)}
        harmonic = {3.3:[[5,10]]}
        with patch.object(config, 'BRANCH_HARMONIC_K', .20), \
             patch.object(bp,'extract_branch_probe_2port_s_parameters',return_value=(sp,.01)):
            result = bp.search_optimal_branch_dimensions(None,'out','tap',target,
                w_candidates=[1.0],l_range=(4,4),l_steps=1,harmonic_target=harmonic)
        score = result['score_breakdown']
        self.assertAlmostEqual(sum(score[k] for k in ('fundamental','harmonic','worst_point_penalty')),result['predicted_cost'])
        self.assertEqual(score['harmonic_reference_plane'],'open_stub_input_ideal_model')
        self.assertEqual(score['harmonic_points'][0]['freq_ghz'],6.6)

    def test_candidate_summary_counts_attempts_and_selection_once(self):
        from passive_growth import summarize_candidate_events
        events = [dict(action='branch_location',location='internal',success=False,elapsed_sec=2,solver_calls=1),
                  dict(action='branch',location='internal',success=True,elapsed_sec=3,solver_calls=4),
                  dict(action='branch',location='internal',selected=True),
                  dict(action='trunk',success=True,elapsed_sec=5,solver_calls=2)]
        branch = dict(action='branch',location='internal')
        trunk = dict(action='trunk')
        summary = summarize_candidate_events(events,[branch,trunk],{id(branch)})
        self.assertEqual(summary['internal'],dict(attempted=2,geometry_passed=1,evaluated=1,selected=1,elapsed_sec=5.0,solver_calls=5))
        self.assertEqual(summary['trunk']['selected'],0)
        self.assertIsNone(summary['trunk']['geometry_passed'])

    def test_search_budget_and_branch_grid(self):
        self.assertEqual(config.PASSIVE_GROWTH_BEAM_WIDTH,3)
        self.assertEqual(config.PASSIVE_BRANCH_SPLIT_FRACTIONS,(.25,1/3,.5,2/3,.75))
        self.assertEqual((config.PASSIVE_BRANCH_WIDTH_MIN_MM,config.PASSIVE_BRANCH_WIDTH_MAX_MM,
                          config.PASSIVE_BRANCH_WIDTH_POINTS),(1.0,5.0,9))
        self.assertEqual(config.PASSIVE_BIAS_LENGTH_POINTS,39)

    def test_bias_second_segment_and_no_third(self):
        graph=create_3port_skeleton(False,(3,5))
        add_fixed_interfaces(graph,'out')
        s={round(p['freq_ghz'],2):(0j,.2+0j,.2+0j,0j) for p in self.target}
        with patch.object(bias_growth,'extract_branch_probe_2port_s_parameters',return_value=(s,.01)), patch('srft_synthesizer.refine_complete_network',return_value=float('inf')):
            out, result, events=bias_growth.grow_bias(graph,'out',self.target,Evaluator(),lambda g,m,e,r:(g,m))
        self.assertEqual(len([e for e in events if e['action']=='bias_growth']),2)
        self.assertEqual(len([c for k,c in out.components.items() if 'bias' in k and c.comp_type=='TL' and not c.params.get('interface_role')]),2)
        self.assertEqual(result['isolation_db'],-27)

    def test_isolation_boundary_and_no_invalid_fallback(self):
        graph=create_3port_skeleton(False,(3,5))
        self.assertEqual(config.IN_S31_ISOLATION_MIN_DB, -20.0)
        allowed = dict(graph=graph, metrics=metric(-20.0))
        weak = dict(graph=graph, metrics=metric(-19.99))
        high_resistance = dict(graph=graph, metrics=dict(metric(-21), dc_feed_resistance_ohm=config.R_DC_MAX+.01))
        disconnected = dict(graph=graph, metrics=dict(metric(-21), dc_connected=False))
        unknown_resistance = dict(graph=graph, metrics=dict(metric(-21), dc_feed_resistance_ohm=None))
        self.assertEqual(choose_candidates([weak, high_resistance, disconnected, unknown_resistance], 3), [])
        self.assertEqual(choose_candidates([weak, allowed], 3), [allowed])

    def test_first_bias_acceptable_still_tries_second(self):
        graph=create_3port_skeleton(False,(3,5))
        add_fixed_interfaces(graph,'out')
        s={round(p['freq_ghz'],2):(0j,.2+0j,.2+0j,0j) for p in self.target}
        class Good:
            def evaluate(self, graph): return metric(-27)
        with patch.object(bias_growth,'extract_branch_probe_2port_s_parameters',return_value=(s,.01)), patch('srft_synthesizer.refine_complete_network',return_value=float('inf')):
            out, result, events=bias_growth.grow_bias(graph,'out',self.target,Good(),lambda g,m,e,r:(g,m))
        self.assertEqual(len([e for e in events if e['action']=='bias_growth']),2)
        self.assertFalse(events[-1]['selected'])
        self.assertEqual(events[-1]['comparison']['reason'],'equal')
        self.assertEqual(sum(c.comp_type=='TL' and 'bias' in k and not c.params.get('interface_role') for k,c in out.components.items()),1)

    def test_acceptable_first_bias_keeps_better_second_on_both_sides(self):
        from circuit_graph import create_3port_input_skeleton
        s = {round(p['freq_ghz'],2):(0j,.2+0j,.2+0j,0j) for p in self.target}
        class Better:
            def evaluate(self, graph):
                n = sum(c.comp_type == 'TL' and 'bias' in k and not c.params.get('interface_role') for k,c in graph.components.items())
                m = metric(-27)
                m['max_distance'] = .1 if n == 2 else .2
                return m
        for role, factory in (('out',create_3port_skeleton),('in',create_3port_input_skeleton)):
            with self.subTest(role=role):
                graph = factory(False,(3,5))
                add_fixed_interfaces(graph,role)
                with patch.object(bias_growth,'extract_branch_probe_2port_s_parameters',return_value=(s,.01)), patch('srft_synthesizer.refine_complete_network',return_value=float('inf')):
                    out, result, events = bias_growth.grow_bias(graph,role,self.target,Better(),lambda g,m,e,r:(g,m))
                self.assertTrue(events[-1]['selected'])
                self.assertEqual(events[-1]['comparison']['decisive_metric'],'max_target_distance')
                self.assertEqual(events[-1]['comparison']['reason'],'improved')
                self.assertEqual(result['max_distance'],.1)
                self.assertEqual(sum(c.comp_type == 'TL' and 'bias' in k and not c.params.get('interface_role') for k,c in out.components.items()),2)

    def test_failed_second_reverts_but_stays_unmet(self):
        graph=create_3port_skeleton(False,(3,5))
        add_fixed_interfaces(graph,'out')
        s={round(p['freq_ghz'],2):(0j,.2+0j,.2+0j,0j) for p in self.target}
        class Bad:
            def evaluate(self, graph): return metric(-19)
        with patch.object(bias_growth,'extract_branch_probe_2port_s_parameters',return_value=(s,.01)), patch('srft_synthesizer.refine_complete_network',return_value=float('inf')):
            out, result, events=bias_growth.grow_bias(graph,'out',self.target,Bad(),lambda g,m,e,r:(g,m))
        self.assertEqual(len([e for e in events if e['action']=='bias_growth']),2)
        self.assertFalse(events[-1]['selected'])
        self.assertEqual(sum(c.comp_type=='TL' and 'bias' in k and not c.params.get('interface_role') for k,c in out.components.items()),1)
        self.assertEqual(result['isolation_db'],-19)


if __name__ == '__main__':
    unittest.main()
