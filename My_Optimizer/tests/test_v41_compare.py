"""Offline regression for the pruning gate and isolated three-stage handoff."""
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'core')]

import config
import pipeline_v41_compare as comparison
from physical_growth_dispatch import worst_frequency_direction


class Version41Comparison(unittest.TestCase):
    def test_uncertainty_and_tied_worst_keep_candidate(self):
        parent = [dict(freq_ghz=f, normalized_excess=2, resolution_tolerance_gamma=.05,
                       direction=[1,0], distance_gamma=.15) for f in (2.6,3.3)]
        prediction = [dict(freq_ghz=f, target_projection=-.15, distance_gamma=.30) for f in (2.6,3.3)]
        self.assertTrue(worst_frequency_direction(parent,prediction,.02)['skip'])
        prediction[1]['target_projection'] = .1
        self.assertFalse(worst_frequency_direction(parent,prediction,.02)['skip'])
        prediction[1]['target_projection'] = -.01
        self.assertFalse(worst_frequency_direction(parent,prediction,.02)['skip'])
        self.assertFalse(worst_frequency_direction(parent,prediction[:1],.02)['skip'])
        self.assertFalse(worst_frequency_direction(parent,prediction,None)['skip'])
        for point in parent:
            point['normalized_excess'] = 0
        self.assertEqual(worst_frequency_direction(parent,prediction,.02)['reason'],'target_met')

    def test_a_calibration_ignores_unpaired_candidate_and_uses_initial_ads(self):
        points = [dict(freq_ghz=f, gamma=[0,0]) for f in config.target_freqs()]
        actual = [dict(freq_ghz=f,z_actual=[60,0]) for f in config.target_freqs()]
        refined = [dict(freq_ghz=f,z_actual=[90,0]) for f in config.target_freqs()]
        records = []
        for cid in ('one','two','three','unpaired'):
            records.append(dict(action='smith_candidate_order',candidate_id=cid,candidate_action='trunk',direction=dict(points=points)))
            if cid!='unpaired':
                records.append(dict(action='trunk',candidate_id=cid,success=True,
                    refinement=dict(before=dict(response=dict(points=actual))),metrics=dict(response=dict(points=refined))))
        data = comparison.calibrate({'out':dict(records=records)}, {}, 'demo-A')
        self.assertEqual(data['paired_candidates']['out']['trunk'],3)
        self.assertAlmostEqual(data['uncertainty_gamma']['out']['trunk'],1/11)

    def test_comparison_routes_each_pair_to_its_own_joint_stage(self):
        trace = []
        freq_points = [dict(freq_ghz=f,z_actual=[50,0],distance=.2) for f in config.target_freqs()]
        contract = dict(version='v41',smith_mode='verified_pruning',source={},targets={r:dict(target_path=r) for r in ('in','out')})

        def passive(_stages,_args,dirs,*,stage_args,run_env,log_dir):
            group = run_env['MY_OPT_EXPERIMENT_GROUP']
            trace.append(group+'_passive')
            self.assertEqual('--direction-calibration' in stage_args[1],group=='B')
            self.assertEqual('--direction-calibration' in stage_args[2],group=='B')
            log_dir.mkdir(parents=True)
            for role,(stage,_,filename) in comparison.STAGE_INFO.items():
                folder = dirs[stage]
                folder.mkdir(parents=True)
                net = folder/f'{role}.net'
                net.write_text(group+role,encoding='utf8')
                run_id = run_env['MY_OPT_RUN_ID']
                history = folder/'history.jsonl'
                rows = [dict(action='growth_start',sha256=role,metrics=dict(response=dict(points=freq_points))),
                        dict(action='solver_budget',used=2,limit=4000)]
                history.write_text(''.join(json.dumps(dict(row,role=role,run_id=run_id,group=group))+'\n' for row in rows),encoding='utf8')
                (folder/filename).write_text(json.dumps(dict(run_id=run_id, group=group, role=role, version='v41',
                    execution_complete=True, stop_reason='round_limit', performance_pass=False, point_details=freq_points,
                    acceptance=[],time_breakdown={},history_file=str(history),metadata=dict(smith_mode='verified_pruning',target_path=role),
                    candidates=[dict(path=str(net),sha256=hashlib.sha256(net.read_bytes()).hexdigest())])),encoding='utf8')

        def child(cmd, **kwargs):
            if '--run-dir' in cmd:
                trace.append(Path(cmd[-1]).name+'_plot')
                return
            dest = Path(cmd[cmd.index('--out-dir')+1])
            group = kwargs['env']['MY_OPT_EXPERIMENT_GROUP']
            trace.append(group+'_joint')
            handoff = json.loads((dest/'handoff.json').read_bytes())
            for role,flag in [('in','--input-net'),('out','--output-net')]:
                self.assertEqual(Path(cmd[cmd.index(flag)+1]).read_text(encoding='utf8'),group+role)
                self.assertEqual(handoff['networks'][role]['path'],cmd[cmd.index(flag)+1])
            (dest/'joint_eval_summary.json').write_text(json.dumps(dict(pipeline_run_id=handoff['run_id'],
                execution_complete=True,solver_valid=True,performance_pass=False,acceptance=[],results=[],hb_objective={},
                track_a_cmaes={})),encoding='utf8')

        with TemporaryDirectory() as tmp, patch.object(comparison,'WORK',Path(tmp)), \
             patch.object(comparison,'preflight',return_value=contract), patch.object(comparison,'result_fingerprint',return_value={}), \
             patch.object(comparison,'reusable_result',return_value=True), \
             patch.object(comparison,'read_explicit_target',side_effect=lambda path,role: ({},dict(target_path=path))), \
             patch('pipeline_launch._run_parallel_passive',side_effect=passive), patch('license_manager.ensure_license'), \
             patch('pipeline_stage3_joint._build_tunable_interface',return_value={'n_vars':4}), \
             patch.object(comparison.subprocess,'run',side_effect=child):
            comparison.run_comparison()
            [status] = (Path(tmp)/'compare').glob('*/status.json')
            self.assertEqual(json.loads(status.read_bytes())['state'],'DONE')
            group_dir = status.parent/'A'
            (group_dir/'02_input_network'/'in.net').write_text('changed after handoff',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'哈希不符'):
                comparison.validate_passive(group_dir,'in',status.parent.name+'-A','A',contract)
        self.assertEqual(trace,['A_passive','B_passive','A_joint','B_joint','A_plot','B_plot'])

    def test_missing_explicit_cma_input_never_uses_default(self):
        from pipeline_stage3_joint import _pick_net_path
        with TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                _pick_net_path(str(Path(tmp)/'missing.net'),'02_input_network/best_input_circuit.net')


if __name__ == '__main__':
    unittest.main()
