"""Stage4-only precision settings and timing records; no ADS/HFSS calls."""
import ast
import io
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack,redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import numpy as np
from shapely.geometry import box

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core')]
import config
import pipeline_stage4_em_filleted as stage
from circuit_graph import create_3port_skeleton,create_3port_input_skeleton
from ads_translator import ADSNetlistTranslator
from ads_hb_simulator import ADSHBSimulator,HBSimulationResult


def touchstone(path,upper):
    freqs=np.arange(config.TARGET_BAND[0],upper+config.F_STEP/2,config.F_STEP)
    path.write_text('# GHz S RI R 50\n'+''.join(str(f)+' '+' '.join(['0 0']*9)+'\n' for f in freqs),encoding='utf8')


def convergence(path,target=1,current=1,delta=.01,converged='Yes'):
    path.write_text(f"Target Consecutive Passes : {target}\nCurrent Consecutive Passes : {current}\nConverged : {converged}\nPass Number|Solved Elements|Max Mag. Delta S|\n1|100|N/A|\n2|130|{delta}|\n",encoding='utf8')


def profile(folder):
    path=folder/'Fixture.aedtresults/Fixture.results/run.profile';path.parent.mkdir(parents=True)
    text=''
    for name,duration in [('Solution Process','00:06:51'),('Initial Meshing','00:00:10'),('Adaptive Meshing','00:01:40'),('Frequency Sweep','00:05:00')]:
        text+=f"$begin 'ProfileGroup'\nName='{name}'\n$begin 'TotalInfo'\nI(1, 'Elapsed Time', '{duration}')\n$end 'TotalInfo'\n$end 'ProfileGroup'\n"
    path.write_text(text,encoding='utf8');return path


class Stage4Settings(unittest.TestCase):
    def test_generated_settings_follow_band_and_leave_global_hb_unchanged(self):
        poly=box(0,0,8,8);net=dict(role='out',ports=[],polygons=[poly],ground_pads=[])
        board=dict(networks=[net],polygons=[poly],bounds=poly.bounds,name='Speed_Test')
        self.assertEqual(config.HB_ORDER,5)
        self.assertEqual(config.EM_HB_ORDER,7)
        for band in ((2.6,4.0),(3.0,5.0),(1.8,3.6)):
            with tempfile.TemporaryDirectory() as folder,patch.object(config,'TARGET_BAND',band):
                script,_=stage.write_hfss_script(board,folder)
                tree=ast.parse(script.read_text(encoding='utf8'))
                constants={node.targets[0].id:ast.literal_eval(node.value) for node in tree.body
                           if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name)
                           and isinstance(node.value,ast.Constant)}
                self.assertAlmostEqual(constants['FMAX'],7*band[1])
                self.assertEqual(constants['FSETUP'],16.0)
                self.assertEqual(constants['CONVERGED_PASSES'],1)
                self.assertEqual(constants['INTERP_TOL'],1.0)
                self.assertEqual(constants['DELTA'],.02)
                compile(script.read_text(encoding='utf8'),str(script),'exec')
        self.assertEqual(config.HB_ORDER,5)

    def test_touchstone_checks_seventh_harmonic_coverage_and_keeps_density_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'fixture.s3p'
            touchstone(path,7*config.TARGET_BAND[1])
            self.assertGreaterEqual(stage.validate_touchstone(path,3)['freq_max_ghz'],28-1e-8)
            touchstone(path,4*config.TARGET_BAND[1])
            with self.assertRaisesRegex(ValueError,'全部HB谐波'):stage.validate_touchstone(path,3)
            path.write_text('# GHz S RI R 50\n2.6 '+' '.join(['0 0']*9)+'\n28 '+' '.join(['0 0']*9)+'\n')
            with self.assertRaisesRegex(ValueError,'密度不足'):stage.validate_touchstone(path,3)

    def test_convergence_accepts_one_pass_but_not_failed_delta_or_unconfirmed_status(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'convergence.csv';convergence(path)
            self.assertEqual(stage.validate_convergence(Path(folder)),.01)
            for args in (dict(current=0),dict(delta=.03),dict(converged='No'),dict(target=2,current=1)):
                convergence(path,**args)
                with self.assertRaises(RuntimeError):stage.validate_convergence(Path(folder))

    def test_numerical_settings_participate_in_fingerprint(self):
        ip=ROOT/'results/03_joint_evaluation/best_joint_input_circuit.net'
        op=ROOT/'results/03_joint_evaluation/best_joint_output_circuit.net'
        original=stage.stage4_fingerprint(ip,op)
        for key,value in [('EM_HB_ORDER',5),('EM_MIN_CONVERGED_PASSES',2),('EM_INTERPOLATION_TOLERANCE_PERCENT',.2)]:
            with patch.object(config,key,value):self.assertNotEqual(original,stage.stage4_fingerprint(ip,op))
        self.assertEqual(original['config']['HB_ORDER'],5)


class Stage4Timing(unittest.TestCase):
    def test_profile_is_parsed_without_inventing_missing_measurements(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            missing=stage.read_hfss_timings(folder)
            self.assertIsNone(missing['adaptive_meshing_sec'])
            self.assertIsNone(missing['frequency_sweep_sec'])
            profile(folder)
            (folder/'hfss_timings.json').write_text(json.dumps(dict(hfss_modeling_sec=2.5,hfss_analyze_sec=411.2)))
            times=stage.read_hfss_timings(folder)
            self.assertEqual(times['initial_meshing_sec'],10)
            self.assertEqual(times['adaptive_meshing_sec'],100)
            self.assertEqual(times['frequency_sweep_sec'],300)
            self.assertEqual(times['hfss_solution_sec'],411)
            self.assertEqual(times['hfss_modeling_sec'],2.5)
            (folder/'hfss_timings.json').write_text('{')
            times=stage.read_hfss_timings(folder)
            self.assertIsNone(times['hfss_modeling_sec'])
            self.assertEqual(times['frequency_sweep_sec'],300)

    def run_pipeline(self,root,fail_hb=False):
        upstream=root/'results/03_joint_evaluation';upstream.mkdir(parents=True)
        for name,graph in [('best_joint_input_circuit.net',create_3port_input_skeleton()),('best_joint_output_circuit.net',create_3port_skeleton())]:
            (upstream/name).write_text(ADSNetlistTranslator().generate_sparam_netlist(graph),encoding='utf8')
        (upstream/'joint_eval_summary.json').write_text(json.dumps(dict(state='DONE',freqs_ghz=list(config.target_freqs()),pin_sweep=[30,30,1],pae_mean=60)))
        constructor=ADSHBSimulator
        def sim_factory(**kwargs):
            self.assertEqual(kwargs['hb_order'],7)
            self.assertEqual(kwargs['pin_start'],kwargs['pin_stop'])
            with patch('ads_hb_simulator.ads_environment',return_value={}):sim=constructor(**kwargs)
            result=HBSimulationResult(success=True,pin_dbm=[config.PIN_DBM],selected_pin=config.PIN_DBM,pae_at_33=60,
                pout_at_33=42,pdc_at_33=25,pin_accepted_w=[.5])
            sim.simulate_netlist=Mock(side_effect=RuntimeError('fixture HB failure') if fail_hb else None,return_value=result)
            build=sim.build_dual_network_hb_netlist
            def netlist(*args,**options):
                text=build(*args,**options)
                self.assertIn('Order[1]=7',text)
                self.assertIn('MaxOrder=8',text)
                return text
            sim.build_dual_network_hb_netlist=netlist
            return sim
        def process(command,**kwargs):
            folder=Path(kwargs['cwd'])
            name='Input_Network_3Port.s3p' if folder.name=='input_3port' else 'Filleted_Stepped_3Port.s3p'
            touchstone(folder/name,7*config.TARGET_BAND[1])
            convergence(folder/'convergence.csv');profile(folder)
            (folder/'hfss_timings.json').write_text(json.dumps(dict(hfss_modeling_sec=2,hfss_analyze_sec=411)))
            return SimpleNamespace(poll=lambda:0,returncode=0,pid=0)
        with ExitStack() as stack:
            stack.enter_context(patch.object(stage,'ROOT',root))
            stack.enter_context(patch('version_manager.reusable_result',return_value=True))
            stack.enter_context(patch.object(stage,'stage4_fingerprint',return_value={'input_sha256':'fixture-in','output_sha256':'fixture-out'}))
            stack.enter_context(patch.object(stage,'ensure_license'))
            stack.enter_context(patch.object(stage.subprocess,'Popen',side_effect=process))
            stack.enter_context(patch.object(stage,'ADSHBSimulator',side_effect=sim_factory))
            stack.enter_context(patch('stage4_plotter.generate_stage4_plots'))
            stack.enter_context(patch('pipeline_launch._write_status'))
            stack.enter_context(redirect_stdout(io.StringIO()))
            return stage.run_em_cstl_pipeline()

    def test_orchestration_uses_seventh_order_and_writes_separate_times(self):
        with tempfile.TemporaryDirectory() as folder:
            summary=self.run_pipeline(Path(folder))
            self.assertEqual(summary['hb_order'],7)
            self.assertEqual(summary['stage3_hb_order'],5)
            self.assertFalse(summary['hb_order_matches_stage3'])
            self.assertEqual(summary['timings']['adaptive_meshing_sec'],100)
            self.assertEqual(summary['timings']['frequency_sweep_sec'],300)
            self.assertGreaterEqual(summary['timings']['ads_hb_sec'],0)
            self.assertEqual(json.loads(Path(summary['run_dir'],'stage4_timings.json').read_text()),summary['timings'])
            self.assertEqual(summary['state'],'DONE')
            self.assertEqual(summary['geometry_scope'],'separate_input_output_3port')
            self.assertTrue(Path(summary['input_sparameter_file']).is_file())
            self.assertEqual(config.HB_ORDER,5)

    def test_hb_failure_keeps_available_timing_and_marks_paused(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError,'fixture HB failure'):self.run_pipeline(Path(folder),fail_hb=True)
            status=next(Path(folder,'results/04_em_filleted_validation/output_3port').glob('*/status.json'))
            summary=json.loads(status.read_text(encoding='utf8'))
            self.assertEqual(summary['state'],'PAUSED')
            self.assertEqual(summary['timings']['frequency_sweep_sec'],300)
            self.assertGreaterEqual(summary['timings']['ads_hb_sec'],0)
            self.assertTrue(Path(summary['run_dir'],'stage4_timings.json').exists())


if __name__=='__main__':unittest.main()
