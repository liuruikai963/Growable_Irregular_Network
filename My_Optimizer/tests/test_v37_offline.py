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
        return metric(-27 if n == 2 else -20)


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

    def test_unmet_bias_can_remain_searchable(self):
        graph=create_3port_skeleton(False,(3,5))
        candidate=dict(graph=graph,metrics=metric(-20))
        self.assertEqual(len(choose_candidates([candidate],3)),1)

    def test_first_bias_acceptable_needs_no_second(self):
        graph=create_3port_skeleton(False,(3,5))
        add_fixed_interfaces(graph,'out')
        s={round(p['freq_ghz'],2):(0j,.2+0j,.2+0j,0j) for p in self.target}
        class Good:
            def evaluate(self, graph): return metric(-27)
        with patch.object(bias_growth,'extract_branch_probe_2port_s_parameters',return_value=(s,.01)), patch('srft_synthesizer.refine_complete_network',return_value=float('inf')):
            out, result, events=bias_growth.grow_bias(graph,'out',self.target,Good(),lambda g,m,e,r:(g,m))
        self.assertEqual(len([e for e in events if e['action']=='bias_growth']),1)
        self.assertEqual(sum(c.comp_type=='TL' and 'bias' in k and not c.params.get('interface_role') for k,c in out.components.items()),1)

    def test_failed_second_reverts_but_stays_unmet(self):
        graph=create_3port_skeleton(False,(3,5))
        add_fixed_interfaces(graph,'out')
        s={round(p['freq_ghz'],2):(0j,.2+0j,.2+0j,0j) for p in self.target}
        class Bad:
            def evaluate(self, graph): return metric(-20)
        with patch.object(bias_growth,'extract_branch_probe_2port_s_parameters',return_value=(s,.01)), patch('srft_synthesizer.refine_complete_network',return_value=float('inf')):
            out, result, events=bias_growth.grow_bias(graph,'out',self.target,Bad(),lambda g,m,e,r:(g,m))
        self.assertEqual(len([e for e in events if e['action']=='bias_growth']),2)
        self.assertFalse(events[-1]['selected'])
        self.assertEqual(sum(c.comp_type=='TL' and 'bias' in k and not c.params.get('interface_role') for k,c in out.components.items()),1)
        self.assertEqual(result['isolation_db'],-20)


if __name__ == '__main__':
    unittest.main()
