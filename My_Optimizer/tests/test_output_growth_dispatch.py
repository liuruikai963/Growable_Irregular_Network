"""Graph-state dispatch regressions; physical construction, no external solver."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'core')]
import config
import pipeline_stage1_output as stage1
from circuit_graph import create_3port_skeleton


class OutputDispatch(unittest.TestCase):
    def setUp(self):
        trajectory = json.loads((ROOT/'core/broadband_zopt_trajectory.json').read_text(encoding='utf8'))['trajectory']
        self.target = patch('target_guard.ensure_target', return_value=trajectory)
        self.correction = patch('srft_synthesizer.refine_complete_network', return_value=0.1)
        self.target.start(); self.correction.start()
        self.addCleanup(self.target.stop); self.addCleanup(self.correction.stop)

    def candidate(self, graph, isolation=-10):
        return SimpleNamespace(graph=graph, result=SimpleNamespace(hb_metrics=dict(
            isolation={'out':isolation},load_region={'max_distance':0.3})))

    def construct(self):
        graph=create_3port_skeleton()
        for operator in (stage1.grow_bias_choke,stage1.grow_trunk_step,stage1.mount_harmonic_stub):
            self.assertTrue(operator(graph)[0])
        return graph

    def test_real_subgraphs_activate_dependency_order(self):
        graph=create_3port_skeleton()
        for action,operator in zip(('bias','offset','stub'),(
                stage1.grow_bias_choke,stage1.grow_trunk_step,stage1.mount_harmonic_stub)):
            decision=stage1.output_growth_decision(self.candidate(graph))
            self.assertEqual(decision['action'],action)
            self.assertEqual(sum(decision['eligible']),1)
            self.assertTrue(operator(graph)[0])
        self.assertEqual(stage1.output_growth_decision(self.candidate(graph))['action'],'trunk')

    def test_construction_flags_do_not_claim_isolation_pass(self):
        graph=self.construct()
        for isolation in (-5,-40):
            decision=stage1.output_growth_decision(self.candidate(graph,isolation))
            self.assertEqual(decision['construction_state'],dict(b=1,o=1,h=1))
            self.assertEqual(decision['action'],'trunk')
            self.assertEqual(decision['residuals']['isolation_deficit_db'],max(0,isolation-config.IN_S31_ISOLATION_MIN_DB))

    def test_attempt_budget_terminates_without_claiming_convergence(self):
        graph=self.construct()
        with patch.object(config,'MAX_TRUNK_SECTIONS',4):
            decision=stage1.output_growth_decision(self.candidate(graph),{3})
            self.assertEqual(decision['next_trunk_sections'],4)
            decision=stage1.output_growth_decision(self.candidate(graph),{3,4})
            self.assertIsNone(decision['action'])
            self.assertEqual(decision['stop_reason'],'trunk_search_budget_exhausted')
            self.assertEqual(decision['activation'],[0,0,0,1])
            self.assertEqual(decision['eligible'],[0,0,0,0])

    def test_partial_or_disconnected_stub_is_rejected(self):
        graph=self.construct()
        root=next(c for c in graph.components if 'sis_root' in c)
        graph.disconnect(root,'N_decouple_stub_mount')
        graph.connect(root,graph.comp_to_nets['P_VDD'][0])
        with self.assertRaisesRegex(ValueError,'支路接点'):
            stage1.output_growth_decision(self.candidate(graph))

    def test_dc_break_is_rejected_before_dispatch(self):
        graph=create_3port_skeleton()
        graph.disconnect('TL_bias',graph.comp_to_nets['TL_bias'][0])
        with self.assertRaisesRegex(ValueError,'端点不完整'):
            stage1.output_growth_decision(self.candidate(graph))


if __name__=='__main__':
    unittest.main()
