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
from lamarckian_tuner import lamarckian_refine


def result(graph,pae=60,*,role='out',pout=42,minimum=None,context='test'):
    points={f:dict(pae=pae,pout=pout,pdc=20,gain=pout-config.PIN_DBM,pin_accepted_w=.5)
            for f in config.target_freqs()}
    metrics=hb_metrics(points)
    if minimum is not None:metrics['pae_min']=minimum
    return SimpleNamespace(success=True,hb_metrics=metrics,cache_context=context,
                           evaluation_key=evaluation_key(graph,role,context))


class TerminalHB(unittest.TestCase):
    def test_full_sweep_has_4n_trials_and_independent_coordinates(self):
        graph=create_3port_skeleton();initial=copy.deepcopy(graph.components)
        visited=[]
        def evaluate(trial,run):
            changes=[(c,p) for c in initial for p in ('W','L') if initial[c].comp_type=='TL'
                     and initial[c].params[p]!=trial.components[c].params[p]]
            self.assertEqual(len(changes),1);visited.extend(changes)
            return result(trial,59)
        # Geometry is separately tested using physical fixtures; isolate coordinate coverage here.
        with patch('lamarckian_tuner.validate_geometry'),patch('lamarckian_tuner.parameter_bounds',return_value=(1e-6,100)):
            best,res,report=lamarckian_refine(graph,evaluate,result(graph),role='out')
        n=sum(c.comp_type=='TL' and not c.is_locked for c in graph.components.values())
        self.assertEqual(report['evaluated'],4*n)
        self.assertEqual(report['single_frequency_hb_calls'],4*n*len(config.target_freqs()))
        self.assertEqual(report['accepted'],0)
        self.assertEqual(report['before'],report['after'])
        self.assertAlmostEqual(res.hb_metrics['pae_mean'],60)
        for cid,c in graph.components.items():self.assertEqual(c.params,best.components[cid].params)
        self.assertEqual(len(set(visited)),2*n)
        json.dumps(report)  # trace must remain serializable and retain complete points/netlists

    def test_both_directions_share_anchor_and_keep_best_result(self):
        graph=create_3port_skeleton()
        first=next(c for c,v in graph.components.items() if v.comp_type=='TL' and not v.is_locked)
        w=graph.components[first].params['W'];seen=[]
        def evaluate(trial,run):
            seen.append((run,trial.components[first].params['W']))
            value=61 if abs(trial.components[first].params['W']-(w+config.HB_TUNE_W_STEP_MM))<1e-6 else 59
            return result(trial,value)
        with patch('lamarckian_tuner.validate_geometry'),patch('lamarckian_tuner.parameter_bounds',return_value=(1e-6,100)):
            best,res,report=lamarckian_refine(graph,evaluate,result(graph),role='out')
        self.assertAlmostEqual(seen[0][1],w+config.HB_TUNE_W_STEP_MM)
        self.assertAlmostEqual(seen[1][1],w-config.HB_TUNE_W_STEP_MM)
        self.assertAlmostEqual(best.components[first].params['W'],w+config.HB_TUNE_W_STEP_MM)
        self.assertEqual(res.hb_metrics['pae_mean'],61)
        self.assertEqual(report['after']['evaluation_key'],evaluation_key(best,'out','test'))
        self.assertEqual(graph.components[first].params['W'],w)  # caller's baseline unchanged

    def test_invalid_candidates_skip_solver_and_solver_errors_propagate(self):
        graph=create_3port_skeleton()
        with patch('lamarckian_tuner.validate_geometry',side_effect=ValueError('collision')):
            _,_,report=lamarckian_refine(graph,lambda *a:self.fail('invalid geometry reached HB'),result(graph),role='out')
        self.assertEqual(report['evaluated'],0)
        with patch('lamarckian_tuner.validate_geometry'),patch('lamarckian_tuner.parameter_bounds',return_value=(1e-6,100)):
            def fail(*args):raise RuntimeError('solver failure')
            with self.assertRaisesRegex(RuntimeError,'solver failure'):
                lamarckian_refine(graph,fail,result(graph),role='out')

    def test_cache_identity_exact_and_sensitive_to_boundary_and_configuration(self):
        graph=create_3port_skeleton();base=evaluation_key(graph,'out','test')
        first=next(c for c,v in graph.components.items() if v.comp_type=='TL')
        trial=graph.clone();trial.components[first].params['W']+=.000001
        self.assertNotEqual(base,evaluation_key(trial,'out','test'))
        self.assertNotEqual(base,evaluation_key(graph,'out','other output network'))
        with patch.object(config,'PIN_DBM',config.PIN_DBM+1):
            self.assertNotEqual(base,evaluation_key(graph,'out','test'))
            with self.assertRaisesRegex(ValueError,'不一致'):
                # simulate a stale baseline passed from an earlier operating point
                old=result(graph);old.evaluation_key=base
                lamarckian_refine(graph,None,old,role='out')

    def test_common_objective_has_no_efficiency_plateau_or_duplicate_gain_penalty(self):
        graph=create_3port_skeleton();m=result(graph,70).hb_metrics
        better=dict(m,pae_mean=72)
        self.assertLess(hb_objective(better)['loss'],hb_objective(m)['loss'])
        self.assertTrue(hb_better(better,m))
        self.assertEqual(hb_objective(dict(m,gain_min=-100)),hb_objective(m))
        tiny_matching=dict(m,pae_mean=69.9,s11_worst=-7.5)
        self.assertFalse(hb_better(tiny_matching,dict(m,s11_worst=-3)))
        # Protect already feasible power and the configurable 50% trough floor.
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

    def test_source_plane_removes_rc_and_uses_s22_not_s11(self):
        graph=create_3port_input_skeleton();original=copy.deepcopy(graph.comp_to_nets)
        points=[dict(freq_ghz=f,region=[dict(r=50,x=0)]) for f in config.target_freqs()]
        def simulate(model):
            self.assertFalse(any('stab' in c.lower() for c in model.components))
            self.assertNotEqual(port_net(model,'gate'),port_net(graph,'gate'))
            return SimpleNamespace(success=True,freqs_ghz=config.target_freqs(),
                s22_complex=[0j]*len(points),s11_complex=[.9+0j]*len(points))
        response=source_region_response(graph,points,simulate)
        self.assertEqual(response['max_distance'],0)
        self.assertEqual(response['reference_plane'],'Tee11_before_stabilizer')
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

    def test_output_evaluator_produces_reusable_complete_hb(self):
        from multi_fidelity_evaluator import MultiFidelityEvaluator
        from ads_translator import ADSNetlistTranslator
        g=create_3port_skeleton()
        with tempfile.TemporaryDirectory() as folder:
            e=MultiFidelityEvaluator.__new__(MultiFidelityEvaluator)
            e.enable_hb=True;e.hb_freqs=config.target_freqs();e.pin_dbm=config.PIN_DBM
            e.pout_min_dbm=config.POUT_MIN_FLOOR;e._eval_cache={}
            e.s21_gate_db=-2;e.s31_gate_db=-25;e.r_dc_gate_ohm=.3
            e.translator=ADSNetlistTranslator()
            e.sp_simulator=SimpleNamespace(work_dir=folder,translator=e.translator,simulate=Mock(return_value=self.sp))
            e.hb_simulator=SimpleNamespace(build_hb_netlist_for_netlist_file=Mock(return_value='fixture'),
                simulate_netlist=Mock(return_value=self.point))
            first=e.evaluate(g,'initial',generation=1)
            cached=e.evaluate(g,'terminal_baseline',generation=5)
            self.assertEqual(first.evaluation_key,cached.evaluation_key)
            self.assertEqual(e.hb_simulator.simulate_netlist.call_count,len(config.target_freqs()))
            self.assertEqual(len(first.hb_metrics['points']),len(config.target_freqs()))
            self.assertEqual(first.cache_context,cached.cache_context)
            self.assertAlmostEqual(first.hb_metrics['pae_mean'],60)
            self.assertEqual(first.hb_metrics['stability'],None)
            self.assertEqual(first.pae_band_min,60)

    def test_input_evaluator_keeps_hb_and_source_plane_distinct(self):
        from input_network_evaluator import InputNetworkEvaluator
        from ads_translator import ADSNetlistTranslator
        with tempfile.TemporaryDirectory() as folder:
            e=InputNetworkEvaluator.__new__(InputNetworkEvaluator)
            e.output_path=Path(folder)/'out.net'
            e.output_path.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_skeleton()),encoding='utf8')
            import hashlib
            e.target=dict(metadata=dict(reference_plane='Tee11_before_stabilizer',
                output_sha256=hashlib.sha256(e.output_path.read_bytes()).hexdigest()),
                trajectory=[dict(freq_ghz=f,region=[dict(r=50,x=0)]) for f in config.target_freqs()])
            e._eval_cache={};e.history=[]
            e.hb=SimpleNamespace(work_dir=folder,build_dual_network_hb_netlist=Mock(return_value='fixture'),simulate_netlist=Mock(return_value=self.point))
            e.sp_simulator=SimpleNamespace(simulate=Mock(return_value=self.sp))
            source_sim=SimpleNamespace(translator=SimpleNamespace(),simulate=Mock(return_value=self.sp))
            with patch('pipeline_stage2_input.evaluate_joint_stability',return_value=self.stability),patch('input_network_evaluator.ADSSimulator',return_value=source_sim):
                graph=create_3port_input_skeleton();first=e.evaluate(graph,'input_base');cached=e.evaluate(graph,'again')
            self.assertEqual(e.hb.simulate_netlist.call_count,len(config.target_freqs()))
            self.assertAlmostEqual(first.hb_metrics['pae_mean'],60)
            self.assertAlmostEqual(first.source_region['max_distance'],0)
            self.assertLess(first.active_s11_worst,-10)
            self.assertEqual(first.evaluation_key,cached.evaluation_key)
            self.assertEqual(len(e.history),1)
            json.dumps(e.history)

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
