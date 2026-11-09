"""Terminal HB control and feedback contracts. All solver responses are synthetic fixtures."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core')]
import config
from circuit_graph import create_3port_skeleton,create_3port_input_skeleton
from network_contract import (evaluation_key,hb_metrics,hb_objective,hb_better,
                              source_region_response,port_net,graph_from_netlist)


def result(graph,pae=60,*,role='out',pout=42,minimum=None,context='test'):
    points={f:dict(pae=pae,pout=pout,pdc=20,gain=pout-config.PIN_DBM,pin_accepted_w=.5)
            for f in config.target_freqs()}
    metrics=hb_metrics(points)
    if minimum is not None:metrics['pae_min']=minimum
    return SimpleNamespace(success=True,hb_metrics=metrics,cache_context=context,
                           evaluation_key=evaluation_key(graph,role,context))


class TerminalHB(unittest.TestCase):




    def test_common_objective_has_no_efficiency_plateau_or_duplicate_gain_penalty(self):
        graph=create_3port_skeleton();m=result(graph,70).hb_metrics
        better=dict(m,pae_mean=72)
        self.assertLess(hb_objective(better)['loss'],hb_objective(m)['loss'])
        self.assertTrue(hb_better(better,m))
        self.assertEqual(hb_objective(dict(m,gain_min=-100)),hb_objective(m))
        tiny_matching=dict(m,pae_mean=69.9,s11_worst=-7.5)
        self.assertFalse(hb_better(tiny_matching,dict(m,s11_worst=-3)))
        # Protect already feasible power and the configured trough floor.
        self.assertFalse(hb_better(dict(m,pae_mean=80,pout_min=40),m))
        self.assertFalse(hb_better(dict(m,pae_mean=80,pae_min=49),m))
        self.assertFalse(hb_better(dict(m,stability_gap=.1),m))
        self.assertTrue(hb_better(dict(m,pout_min=40),dict(m,pout_min=39)))
        self.assertTrue(hb_better(dict(m,pae_min=49),dict(m,pae_min=48)))
        with self.assertRaises(ValueError):hb_objective(dict(m,pae_mean=float('nan')))

    def test_frequency_integration_retains_minimum(self):
        with patch.object(config,'TARGET_BAND',(1,4)),patch.object(config,'target_freqs',return_value=(1,2,4)):
            points={f:dict(pae=p,pout=42,pdc=20,gain=12,pin_accepted_w=.5) for f,p in zip((1,2,4),(40,70,60))}
            m=hb_metrics(points)
            self.assertAlmostEqual(m['pae_mean'],(55+2*65)/3)
            self.assertEqual(m['pae_min'],40)
            with self.assertRaises(ValueError):hb_metrics({1:points[1],2:points[2]})

    def test_gate_source_plane_keeps_rc_and_uses_s22_not_s11(self):
        graph=create_3port_input_skeleton();original=copy.deepcopy(graph.comp_to_nets)
        points=[dict(freq_ghz=f,region=[dict(r=50,x=0)],reference_plane='gate_after_stabilizer') for f in config.target_freqs()]
        def simulate(model):
            self.assertIn('R_Stab',model.components)
            self.assertIn('C_Stab',model.components)
            self.assertEqual(port_net(model,'gate'),port_net(graph,'gate'))
            return SimpleNamespace(success=True,freqs_ghz=config.target_freqs(),
                s22_complex=[0j]*len(points),s11_complex=[.9+0j]*len(points))
        response=source_region_response(graph,points,simulate)
        self.assertEqual(response['max_distance'],0)
        self.assertEqual(response['reference_plane'],'gate_after_stabilizer')
        self.assertEqual(graph.comp_to_nets,original)
        self.assertEqual(response['points'][0]['z_source'],[50.0,0.0])

    def test_shared_source_plane_used_by_srft(self):
        import inspect,srft_synthesizer
        text=inspect.getsource(srft_synthesizer.refine_complete_network)
        self.assertIn('source_region_response',text)
        self.assertNotIn('peers',text)


class EvaluatorWiring(unittest.TestCase):
    def setUp(self):
        self.sp=SimpleNamespace(success=True,s11_complex=[0j]*5,s22_complex=[0j]*5,
            freqs_ghz=config.target_freqs(),mean_s11_band=-15,max_s11_band=-12,
            mean_s21_band=-.2,mean_s31_band=-30,max_s31_band=-28,k_min_band=1.5,
            s21_flatness_band=.1)
        self.point=SimpleNamespace(success=True,pae_at_33=60,pout_at_33=42,pdc_at_33=25,
            gain_at_33=12,selected_pin=config.PIN_DBM,pin_accepted_w=[.5],
            z_drain_h2_ohm=10,z_drain_f0_ohm=complex(15,5),waveform_overlap=.15)
        self.stability=dict(in_band_k_min=1.5,in_band_b1_min=1,
            is_in_band_unconditionally_stable=True,
            points=[dict(freq_ghz=f,s11_mag=.2) for f in config.target_freqs()])



    def test_joint_evaluator_uses_common_objective_and_exact_cache(self):
        import pipeline_stage3_joint as stage
        from ads_translator import ADSNetlistTranslator
        inn=ADSNetlistTranslator().generate_sparam_netlist(create_3port_input_skeleton())
        out=ADSNetlistTranslator().generate_sparam_netlist(create_3port_skeleton())
        points={f:dict(pae=60,pout=42,pdc=25,gain=12,pin_accepted_w=.5) for f in config.target_freqs()}
        stage._JOINT_CACHE.clear()
        with tempfile.TemporaryDirectory() as folder,patch.object(stage,'evaluate_joint_hb',return_value=points) as hb,patch.object(stage,'evaluate_joint_stability',return_value=self.stability),patch.object(stage,'evaluate_bias_isolation',return_value={'in':-30,'out':-30}):
            first=stage._eval_joint_circuit(inn,out,folder,'first')
            second=stage._eval_joint_circuit(inn,out,folder,'same')
            self.assertEqual(hb.call_count,1)
            self.assertEqual(first,second)
            self.assertAlmostEqual(first['loss'],-.6)
            self.assertAlmostEqual(first['score'],60)
            json.dumps(first)
        stage._JOINT_CACHE.clear()


if __name__=='__main__':unittest.main()
