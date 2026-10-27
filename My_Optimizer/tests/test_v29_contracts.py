"""Version29 regressions: no external solver or licence calls."""
import copy
import io
import json
import math
import sys
import tempfile
import unittest
from contextlib import ExitStack,redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core')]
import config
import srft_synthesizer as srft
import pipeline_stage2_input as stage2
import pipeline_stage3_joint as stage3
from circuit_graph import create_3port_input_skeleton,create_3port_skeleton
from ads_translator import ADSNetlistTranslator
from ads_hb_simulator import ADSHBSimulator,HBSimulationResult
from network_contract import hb_metrics,hb_objective,hb_better


class PassiveCorrection(unittest.TestCase):
    def test_smaller_steps_run_after_large_step_failure_and_bias_is_unchanged(self):
        graph=create_3port_input_skeleton();before=copy.deepcopy(graph.components)
        main='TL_main';target=graph.components[main].params['W']*1.04
        calls=[];report={}
        def response(candidate,points,simulate):
            for cid,c in before.items():
                if cid!=main:self.assertEqual(candidate.components[cid].params,c.params)
            calls.append(copy.deepcopy(candidate.components[main].params))
            distance=0.0 if abs(candidate.components[main].params['W']-target)<1e-5 else 1.0
            return dict(max_distance=distance,reference_plane='Tee11_before_stabilizer',
                        points=[dict(freq_ghz=f,z_source=[50,0],distance=distance) for f in config.target_freqs()])
        sim=SimpleNamespace(translator=ADSNetlistTranslator())
        with ExitStack() as stack:
            stack.enter_context(patch('ads_simulator.ADSSimulator',return_value=sim))
            stack.enter_context(patch('network_contract.source_region_response',side_effect=response))
            stack.enter_context(patch('board_geometry.prepare_geometry_seed'))
            stack.enter_context(patch('board_geometry.validate_geometry'))
            stack.enter_context(patch('board_geometry.geometry_step',side_effect=lambda old,new,role:new))
            value=srft.refine_complete_network(graph,'in',[],component_ids=[main],
                max_evals=1,complete_sweep=True,report=report)
        self.assertEqual(value,0)
        self.assertEqual([r['fraction'] for r in report['sweeps']],[.08,.04,.02])
        self.assertEqual(report['sweeps'][0]['accepted'],0)
        self.assertGreater(report['sweeps'][1]['accepted'],0)
        self.assertAlmostEqual(graph.components[main].params['W'],target,places=5)
        self.assertEqual(report['max_evaluations'],13)
        self.assertEqual(report['solver_calls'],len(calls))
        self.assertEqual(report['stop_reason'],'step_schedule_completed')
        for cid,c in before.items():
            self.assertEqual(graph.components[cid].is_locked,c.is_locked)
            if cid!=main:self.assertEqual(graph.components[cid].params,c.params)
        json.dumps(report,allow_nan=False)

    def test_real_geometry_and_source_plane_keep_complete_bias_loading(self):
        from network_contract import graph_from_netlist
        from physics_guided_operators import _get_ordered_gate_trunk_tls
        graph=graph_from_netlist((ROOT/'results/02_input_network/best_input_circuit.net').read_text(encoding='utf8'),'in')
        before=copy.deepcopy(graph.components);ids=_get_ordered_gate_trunk_tls(graph)
        target=graph.components['TL_main'].params['W']*1.04;report={}
        def simulate(model,run_id):
            self.assertTrue(any('bias' in cid.lower() for cid in model.components))
            self.assertFalse(any('stab' in cid.lower() for cid in model.components))
            g=.01+abs(model.components['TL_main'].params['W']-target)
            return SimpleNamespace(success=True,freqs_ghz=config.target_freqs(),
                                   s22_complex=[complex(g)]*len(config.target_freqs()))
        sim=SimpleNamespace(translator=ADSNetlistTranslator(),simulate=Mock(side_effect=simulate))
        points=[dict(freq_ghz=f,region=[dict(r=50,x=0)]) for f in config.target_freqs()]
        with patch('ads_simulator.ADSSimulator',return_value=sim):
            srft.refine_complete_network(graph,'in',points,component_ids=ids,complete_sweep=True,report=report)
        for cid,c in before.items():
            if cid not in ids:self.assertEqual(graph.components[cid].params,c.params)
            self.assertEqual(graph.components[cid].is_locked,c.is_locked)
        self.assertEqual(len(report['sweeps']),3)
        self.assertEqual(report['solver_calls'],sim.simulate.call_count)
        self.assertLessEqual(report['after']['source_region']['max_distance'],report['before']['source_region']['max_distance'])

    def test_stage1_default_still_stops_after_unproductive_sweep(self):
        graph=create_3port_skeleton();report={}
        points=[dict(freq_ghz=f,region=[dict(r=50,x=0)]) for f in config.target_freqs()]
        response=SimpleNamespace(success=True,freqs_ghz=config.target_freqs(),s11_complex=[0j]*len(points))
        sim=SimpleNamespace(translator=ADSNetlistTranslator(),simulate=Mock(return_value=response))
        with patch('ads_simulator.ADSSimulator',return_value=sim),patch('board_geometry.prepare_geometry_seed'),patch('board_geometry.validate_geometry'),patch('board_geometry.geometry_step',side_effect=lambda old,new,role:new):
            srft.refine_complete_network(graph,'out',points,report=report)
        self.assertEqual(len(report['sweeps']),1)
        self.assertEqual(report['stop_reason'],'no_improvement')
        n=sum(c.comp_type=='TL' and not c.is_locked for c in graph.components.values())
        self.assertEqual(sim.simulate.call_count,1+4*n)

    def test_growth_passes_only_trunk_without_locking_bias(self):
        from physics_guided_operators import op_grow_gate_matching_cascade_step,_get_ordered_gate_trunk_tls
        graph=create_3port_input_skeleton();before=copy.deepcopy(graph.components);report={}
        target=dict(trajectory=[dict(freq_ghz=f,r_opt=5,x_opt=-2) for f in config.target_freqs()])
        synth=Mock(side_effect=lambda pts,w,l,n:([w]*n,[l]*n,0,[]))
        with patch('gate_target_guard.extract_gate_z_trajectory',return_value=target),patch.object(srft,'synthesize_srft_gate_cascade',synth),patch.object(srft,'refine_complete_network',return_value=.2) as refine:
            ok,_=op_grow_gate_matching_cascade_step(graph,target_n_sections=2,correction_report=report)
        self.assertTrue(ok)
        ids=refine.call_args.kwargs['component_ids']
        self.assertEqual(ids,_get_ordered_gate_trunk_tls(graph))
        self.assertIn('TL_main',ids)
        self.assertFalse(any('bias' in c.lower() for c in ids))
        self.assertTrue(refine.call_args.kwargs['complete_sweep'])
        self.assertIs(refine.call_args.kwargs['report'],report)
        for cid,c in before.items():
            if 'bias' in cid.lower():self.assertEqual(graph.components[cid].params,c.params)
            self.assertEqual(graph.components[cid].is_locked,c.is_locked)


class InputStartup(unittest.TestCase):
    class TerminalReached(Exception):
        pass

    def run_startup(self, isolation_failure=None, distance=.3):
        calls=[];evaluations=[];writes=[];terminal=[]
        target=dict(metadata=dict(grid_step_ohm=.5),trajectory=[
            dict(freq_ghz=f,region=[dict(r=50,x=0)]) for f in config.target_freqs()])
        def evaluate(graph,run_id):
            evaluations.append(graph.clone())
            value=60+len(evaluations)
            points=[dict(freq_ghz=f,z_source=[50,0],distance=distance) for f in config.target_freqs()]
            return SimpleNamespace(success=True,microstrip_count=3,l_agg=0,
                mean_s11_band=-10,max_s11_band=-8,mean_s21_band=-.1,s21_flatness=.1,
                max_s31_band=(-20 if len(evaluations)==isolation_failure else -30),
                source_region=dict(points=points),hb_metrics=dict(pae_mean=value,pae_min=57,pout_min=42))
        def refine(graph,role,points,component_ids=None,max_evals=None,**kwargs):
            before=copy.deepcopy(graph.components)
            ids=component_ids if component_ids is not None else [
                cid for cid,c in graph.components.items() if c.comp_type=='TL' and not c.is_locked]
            for cid in ids:graph.components[cid].params['L']+=.1
            calls.append(dict(ids=list(ids),budget=max_evals,before=before,after=copy.deepcopy(graph.components)))
            kwargs['report']['adjustable_components']=list(ids)
            return .1
        def finish(graph,*args,**kwargs):
            terminal.append(graph.clone())
            raise self.TerminalReached()
        with ExitStack() as stack:
            stack.enter_context(patch.object(stage2,'ensure_license'))
            stack.enter_context(patch('gate_target_guard.extract_gate_z_trajectory',return_value=target))
            stack.enter_context(patch.object(stage2,'InputNetworkEvaluator',return_value=SimpleNamespace(evaluate=evaluate)))
            stack.enter_context(patch.object(srft,'refine_complete_network',side_effect=refine))
            stack.enter_context(patch.object(stage2,'atomic_write_json',side_effect=lambda path,data:writes.append(copy.deepcopy(data))))
            stack.enter_context(patch.object(stage2,'lamarckian_refine',side_effect=finish))
            stack.enter_context(patch.object(stage2,'op_grow_gate_matching_cascade_step',side_effect=AssertionError('no trunk budget')))
            stack.enter_context(patch('subprocess.Popen',side_effect=AssertionError('external process forbidden')))
            stack.enter_context(redirect_stdout(io.StringIO()))
            expected=RuntimeError if isolation_failure else self.TerminalReached
            with self.assertRaises(expected) as raised:
                stage2.run_track_input_cascade(max_cascade_steps=1)
        return calls,evaluations,writes,terminal,str(raised.exception)

    def test_bias_then_all_tl_correction_restore_before_terminal_hb(self):
        calls,evaluations,_,terminal,_=self.run_startup()
        self.assertEqual(len(calls),2)
        bias_ids={cid for cid,c in evaluations[0].components.items() if c.comp_type=='TL' and 'bias' in cid}
        self.assertEqual(set(calls[0]['ids']),bias_ids)
        self.assertEqual(calls[0]['budget'],config.BIAS_TUNE_MAX_EVALS)
        self.assertEqual(set(calls[1]['ids']),bias_ids|{'TL_main'})
        self.assertIsNone(calls[1]['budget'])  # v29's default full-network budget
        for cid,c in calls[0]['before'].items():
            if cid not in bias_ids:self.assertEqual(c.params,calls[0]['after'][cid].params)
        self.assertEqual(len(evaluations),3)  # constructed, bias fit, full-network fit
        self.assertEqual(len(terminal),1)
        for cid in bias_ids|{'TL_main'}:
            self.assertEqual(terminal[0].components[cid].params,calls[1]['after'][cid].params)
            self.assertFalse(terminal[0].components[cid].is_locked)

    def test_each_startup_isolation_failure_stops_before_next_action(self):
        for failure,checkpoint in ((1,'constructed'),(2,'bias_correction'),(3,'initial_network_correction')):
            with self.subTest(checkpoint=checkpoint):
                calls,evaluations,writes,terminal,error=self.run_startup(failure)
                self.assertIn('BIAS_ISOLATION_FAIL',error)
                self.assertEqual(len(calls),failure-1)
                self.assertEqual(len(evaluations),failure)
                self.assertEqual(terminal,[])
                self.assertEqual(writes[-1]['state'],'FAILED_BIAS_ISOLATION')
                gate=writes[-1]['bias_startup_gate']
                self.assertEqual(gate['checkpoint'],checkpoint)
                self.assertEqual(len(gate['checks']),failure)

    def test_initial_network_fit_runs_once_even_if_seed_is_in_region(self):
        calls,_,_,terminal,_=self.run_startup(distance=0)
        self.assertEqual(len(calls),2)
        self.assertEqual(len(terminal),1)

    def test_missing_or_nonfinite_isolation_is_not_accepted(self):
        for value in (None,float('nan'),float('inf')):
            with self.subTest(value=value),patch.object(stage2,'atomic_write_json') as write:
                with self.assertRaisesRegex(RuntimeError,'BIAS_ISOLATION_FAIL'):
                    stage2._check_input_bias_isolation(SimpleNamespace(max_s31_band=value),'v29','fixture','constructed')
                self.assertIsNone(write.call_args.args[1]['bias_startup_gate']['max_s31_db'])


class FixedCMA(unittest.TestCase):
    def run_cma(self,folder,evaluate,numerical_stop=None):
        ip=Path(folder)/'input.net';op=Path(folder)/'output.net'
        ip.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_input_skeleton()),encoding='utf8')
        op.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_skeleton()),encoding='utf8')
        with ExitStack() as stack:
            stack.enter_context(patch.object(stage3,'ensure_license'))
            stack.enter_context(patch.object(stage3,'_eval_joint_circuit',side_effect=evaluate))
            stack.enter_context(patch('network_contract.refresh_netlist_junctions',side_effect=lambda text,role:text))
            stack.enter_context(redirect_stdout(io.StringIO()))
            if numerical_stop:
                factory=stage3.cma.CMAEvolutionStrategy
                def create(*args,**kwargs):
                    es=factory(*args,**kwargs);es.stop=Mock(return_value=numerical_stop);return es
                stack.enter_context(patch.object(stage3.cma,'CMAEvolutionStrategy',side_effect=create))
            return stage3.run_track_a_cmaes(str(ip),str(op),folder)

    @staticmethod
    def evaluation(inn,out,folder,run):
        # Best appears in generation1, later generations cannot overwrite it.
        mean=70 if run=='cma_g1_i0' else 60
        points={f:dict(pae=mean,pout=42,pdc=20,gain=12,pin_accepted_w=.5) for f in config.target_freqs()}
        metrics=hb_metrics(points);objective=hb_objective(metrics)
        return dict(success=True,loss=objective['loss'],score=mean,pae_mean=mean,
            pae_min=mean,pout_min=42,gain_mean=12,hb_metrics=metrics,objective=objective)

    def test_real_pycma_completes_30_generations_and_retains_earlier_best(self):
        with tempfile.TemporaryDirectory() as folder:
            result=self.run_cma(folder,self.evaluation)
            self.assertEqual(result['generations'],30)
            self.assertEqual(result['planned_generations'],30)
            self.assertEqual(result['stop_reason'],'fixed_generation_budget_completed')
            self.assertEqual(result['tuned_pae_mean'],70)
            status=json.loads(Path(result['status_file']).read_text(encoding='utf8'))
            self.assertEqual(status['state'],'DONE')
            trace=[json.loads(line) for line in Path(result['evaluation_history']).read_text(encoding='utf8').splitlines()]
            self.assertTrue(any(r['run_id'].startswith('g30_') for r in trace))
            self.assertEqual(sum(r['accepted'] for r in trace),2)  # base plus generation1

    def test_numerical_guard_records_pause_instead_of_budget_completion(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError,'数值/安全'):
                self.run_cma(folder,self.evaluation,{'tolconditioncov':1e14})
            status=json.loads(Path(folder,'cma_status.json').read_text(encoding='utf8'))
            self.assertEqual(status['state'],'PAUSED')
            self.assertEqual(status['generations'],1)
            self.assertIn('tolconditioncov',status['stop_reason'])

    def test_nonfinite_vector_is_rejected_before_injection(self):
        with self.assertRaisesRegex(ValueError,'非有限'):
            stage3._inject_vector_to_netlists([float('nan')],[dict(role='in',name='x',param='W')],'','')


class EvidenceAndThresholds(unittest.TestCase):
    def test_failed_and_under_floor_results_survive_cleanup(self):
        with tempfile.TemporaryDirectory() as folder:
            sim=ADSHBSimulator.__new__(ADSHBSimulator);sim.work_dir=folder;sim.clean_temp=True
            for result in (HBSimulationResult(success=False),
                           HBSimulationResult(success=True,pae_percent=[54],pout_dbm=[42]),
                           HBSimulationResult(success=True,pae_percent=[60],pout_dbm=[20]),
                           HBSimulationResult(success=True,pae_percent=[float('nan')],pout_dbm=[42])):
                for suffix in ('.net','.ds','.log','.stdout.txt','.stderr.txt'):Path(folder,'candidate'+suffix).write_text('fixture')
                sim._cleanup_temp_files('candidate',(result,))
                for suffix in ('.net','.ds','.log','.stdout.txt','.stderr.txt'):self.assertTrue(Path(folder,'candidate'+suffix).exists())
            good=HBSimulationResult(success=True,pae_percent=[60],pout_dbm=[42])
            sim._cleanup_temp_files('candidate',(good,))
            self.assertFalse(Path(folder,'candidate.ds').exists())

    def test_successful_solver_stdout_is_retained_for_later_candidate_classification(self):
        with tempfile.TemporaryDirectory() as folder:
            sim=ADSHBSimulator.__new__(ADSHBSimulator);sim.work_dir=folder;sim.clean_temp=False
            sim.sim_exe='fixture-solver';sim.dsdump_exe='fixture-dump';sim.env={}
            result=HBSimulationResult(success=True,pae_percent=[-1],pout_dbm=[20])
            sim._parse_hb_dsdump=Mock(return_value=result)
            def process(cmd,**kwargs):
                if cmd[0]==sim.sim_exe:
                    Path(folder,'candidate.ds').write_text('raw fixture')
                    return SimpleNamespace(returncode=0,stdout='HB diagnostic fixture',stderr='warning fixture')
                return SimpleNamespace(returncode=0,stdout='dump fixture',stderr='')
            with patch('ads_hb_simulator.ensure_license'),patch('ads_hb_simulator.check_solver_license'),patch('ads_hb_simulator.subprocess.run',side_effect=process):
                self.assertIs(sim.simulate_netlist('fixture net','candidate'),result)
            self.assertEqual(Path(folder,'candidate.stdout.txt').read_text(),'HB diagnostic fixture')
            self.assertEqual(Path(folder,'candidate.stderr.txt').read_text(),'warning fixture')
            self.assertTrue(Path(folder,'candidate.net').exists())
            self.assertTrue(Path(folder,'candidate.ds').exists())

    def test_stage2_defers_cleanup_until_candidate_can_be_classified(self):
        from input_network_evaluator import InputNetworkEvaluator
        target=dict(metadata=dict(reference_plane='Tee11_before_stabilizer'))
        with patch('gate_target_guard.extract_gate_z_trajectory',return_value=target),patch('gate_target_guard.output_path',return_value=Path('fixture.net')),patch('input_network_evaluator.ADSSimulator'),patch('ads_hb_simulator.ADSHBSimulator') as hb:
            InputNetworkEvaluator(clean_temp=True)
        self.assertFalse(hb.call_args.kwargs['clean_temp'])

    def test_55_floor_guides_acceptance_without_changing_priority(self):
        self.assertEqual(config.HB_PAE_MIN_PERCENT,55)
        m=dict(pae_mean=65,pae_min=56,pout_min=42)
        self.assertFalse(hb_better(dict(m,pae_mean=80,pae_min=54),m))
        self.assertTrue(hb_better(dict(m,pae_mean=64,pae_min=54),dict(m,pae_min=53)))
        self.assertTrue(hb_better(dict(m,pae_min=52,pout_min=42),dict(m,pae_min=60,pout_min=40)))

    def test_stage4_reports_minimum_pae_as_performance_not_solver_failure(self):
        from version_manager import finish_result
        with tempfile.TemporaryDirectory() as folder:
            ip=Path(folder)/'input.net';op=Path(folder)/'output.net'
            ip.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_input_skeleton()),encoding='utf8')
            op.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_skeleton()),encoding='utf8')
            summary={}
            finish_result(summary,[('in',ip),('out',op)],[('最低PAE',54,'>=',config.HB_PAE_MIN_PERCENT,'performance')])
            self.assertTrue(summary['solver_valid'])
            self.assertEqual(summary['state'],'DONE')
            self.assertFalse(summary['performance_pass'])
            self.assertEqual(summary['unmet_requirements'],['最低PAE'])
        # Check the actual EM reporting call, rather than only the shared helper.
        import ast
        tree=ast.parse((ROOT/'pipeline_stage4_em_filleted.py').read_text(encoding='utf8'))
        goals=[node for node in ast.walk(tree) if isinstance(node,ast.Tuple) and node.elts
               and isinstance(node.elts[0],ast.Constant) and node.elts[0].value=='最低PAE']
        self.assertEqual(len(goals),1)
        self.assertEqual(ast.unparse(goals[0].elts[3]),'config.HB_PAE_MIN_PERCENT')


if __name__=='__main__':unittest.main()
