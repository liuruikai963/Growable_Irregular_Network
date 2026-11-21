"""不调用 ADS 的版本32图连接回归检查。"""
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core'))
sys.path.insert(0, str(ROOT / 'tools'))

from ads_translator import ADSNetlistTranslator
from circuit_graph import create_3port_input_skeleton, create_3port_skeleton
from network_contract import junctions
from passive_growth_operators import append_offset_stub, attach_stepped_stub, split_trunk
from physics_guided_operators import (op_seed_gate_bias_ladder, op_seed_output_bias_ladder,
                                      _get_ordered_gate_trunk_tls)
from passive_growth import PassiveEvaluator, choose_candidates, dc_connected, grow, topology_fingerprint
import config


class PassiveOperatorTests(unittest.TestCase):
    def test_split_preserves_length_and_can_add_two_distinct_stubs(self):
        for role in ('in', 'out'):
            with self.subTest(role=role):
                g = create_3port_input_skeleton(False) if role == 'in' else create_3port_skeleton(False)
                (op_seed_gate_bias_ladder if role == 'in' else op_seed_output_bias_ladder)(g)
                original = float(g.components['TL_main'].params['L'])
                width = float(g.components['TL_main'].params['W'])
                node, tail = split_trunk(g, 'TL_main', .5, 1)
                self.assertAlmostEqual(g.components['TL_main'].params['L'] + g.components[tail].params['L'], original)
                self.assertEqual(g.components[tail].params['W'], width)
                attach_stepped_stub(g, node, 1)
                node2, tail2 = split_trunk(g, tail, .5, 2)
                attach_stepped_stub(g, node2, 2)
                stubs = [j for j in junctions(g) if 'sis_root' in j['branch']]
                self.assertEqual(len(stubs), 2)
                self.assertEqual(len({j['net'] for j in stubs}), 2)
                self.assertTrue(g.is_valid_bipartite()[0])
                netlist = ADSNetlistTranslator().generate_sparam_netlist(g)
                self.assertEqual(netlist.count('MTEE_ADS:'), 3)
                if role == 'in':
                    ordered = _get_ordered_gate_trunk_tls(g)
                    self.assertEqual(set(ordered), {'TL_main', tail, tail2})

    def test_refuses_second_branch_at_same_node(self):
        g = create_3port_skeleton(False)
        op_seed_output_bias_ladder(g)
        node, _ = split_trunk(g, 'TL_main', .5, 1)
        attach_stepped_stub(g, node, 1)
        with self.assertRaises(ValueError):
            attach_stepped_stub(g, node, 2)

    def test_appending_second_stub_keeps_first_at_old_endpoint(self):
        for role in ('in','out'):
            with self.subTest(role=role):
                g=create_3port_input_skeleton(False) if role=='in' else create_3port_skeleton(False)
                (op_seed_gate_bias_ladder if role=='in' else op_seed_output_bias_ladder)(g)
                _,first,_=append_offset_stub(g,role,1,2.0)
                end='net_src_rf' if role=='in' else 'N_main_rf'
                self.assertIn(end,g.comp_to_nets[first])
                _,second,_=append_offset_stub(g,role,2,2.0)
                self.assertNotIn(end,g.comp_to_nets[first])
                self.assertIn(end,g.comp_to_nets[second])
                self.assertTrue(g.is_valid_bipartite()[0])
                self.assertEqual(ADSNetlistTranslator().generate_sparam_netlist(g).count('MTEE_ADS:'),3)

    def test_offset_uses_provided_length(self):
        g=create_3port_skeleton(False);op_seed_output_bias_ladder(g)
        offset,_,_=append_offset_stub(g,'out',1,2.5)
        self.assertEqual(g.components[offset].params['L'],2.5)

    def test_two_branches_survive_netlist_and_geometry_round_trip(self):
        from board_geometry import validate_geometry
        from network_contract import graph_from_netlist
        for role in ('in','out'):
            with self.subTest(role=role):
                g=create_3port_input_skeleton(False) if role=='in' else create_3port_skeleton(False)
                (op_seed_gate_bias_ladder if role=='in' else op_seed_output_bias_ladder)(g)
                g.components['TL_main'].params['L']=24
                node,tail=split_trunk(g,'TL_main',.35,1)
                attach_stepped_stub(g,node,1)
                node,tail=split_trunk(g,tail,.5,2)
                attach_stepped_stub(g,node,2)
                validate_geometry(g,role)
                text=ADSNetlistTranslator().generate_sparam_netlist(g)
                restored=graph_from_netlist(text,role)
                validate_geometry(restored,role)
                self.assertEqual(len([j for j in junctions(restored) if 'sis_root' in j['branch']]),2)

    def test_branch_side_survives_netlist_and_geometry_round_trip(self):
        from board_geometry import validate_geometry
        from network_contract import graph_from_netlist,refresh_netlist_junctions
        g=create_3port_skeleton(False);op_seed_output_bias_ladder(g)
        g.components['TL_main'].params['L']=30
        node,tail=split_trunk(g,'TL_main',.35,1)
        first,_=attach_stepped_stub(g,node,1,side=-1)
        node,_=split_trunk(g,tail,.5,2)
        second,_=attach_stepped_stub(g,node,2,side=1)
        original=validate_geometry(g,'out')
        text=ADSNetlistTranslator().generate_sparam_netlist(g)
        restored=graph_from_netlist(refresh_netlist_junctions(text,'out'),'out')
        layout=validate_geometry(restored,'out')
        self.assertEqual(restored.components[first].params['layout_side'],-1)
        self.assertEqual(restored.components[second].params['layout_side'],1)
        self.assertLess(layout['segments'][first].centroid.y,0)
        self.assertGreater(layout['segments'][second].centroid.y,0)
        self.assertAlmostEqual(original['segments'][second].centroid.y,layout['segments'][second].centroid.y,places=5)

    def test_dc_connectivity_for_both_networks(self):
        for role in ('in', 'out'):
            g = create_3port_input_skeleton(False) if role == 'in' else create_3port_skeleton(False)
            self.assertFalse(dc_connected(g, role))
            (op_seed_gate_bias_ladder if role == 'in' else op_seed_output_bias_ladder)(g)
            self.assertTrue(dc_connected(g, role))

    def test_selects_distinct_structures_only_when_close(self):
        g = create_3port_skeleton(False)
        op_seed_output_bias_ladder(g)
        other = g.clone()
        node, _ = split_trunk(other, 'TL_main', .5, 1)
        attach_stepped_stub(other, node, 1)
        self.assertNotEqual(topology_fingerprint(g), topology_fingerprint(other))
        def candidate(graph, value):
            return {'graph': graph, 'metrics': dict(dc_connected=True,dc_feed_resistance_ohm=.01, isolation_db=-30,
                max_distance=value, mean_distance=value, min_s21_db=-1,min_matched_transfer_db=-1)}
        self.assertEqual(len(choose_candidates([candidate(g,.1),candidate(other,.11)],2)),2)
        self.assertEqual(len(choose_candidates([candidate(g,.1),candidate(other,.5)],2)),1)

    def test_close_candidates_consider_transfer_without_selecting_large_miss(self):
        g=create_3port_skeleton(False);other=g.clone()
        node,_=split_trunk(other,'TL_main',.5,1);attach_stepped_stub(other,node,1)
        def candidate(graph,distance,transfer):
            return dict(graph=graph,metrics=dict(dc_connected=True,dc_feed_resistance_ohm=.01,isolation_db=-30,
                max_distance=distance,mean_distance=.1,min_matched_transfer_db=transfer))
        best=choose_candidates([candidate(g,.1,-2),candidate(other,.102,-.5)],1)[0]
        self.assertIs(best['graph'],other)
        best=choose_candidates([candidate(g,.1,-2),candidate(other,.12,-.5)],1)[0]
        self.assertIs(best['graph'],g)

    def test_near_candidates_use_explicit_harmonic_reference(self):
        g=create_3port_skeleton(False);other=g.clone()
        node,_=split_trunk(other,'TL_main',.5,1);attach_stepped_stub(other,node,1)
        def candidate(graph,distance,harmonic):
            return dict(graph=graph,metrics=dict(dc_connected=True,dc_feed_resistance_ohm=.01,isolation_db=-30,
                max_distance=distance,mean_distance=.1,min_matched_transfer_db=-1,
                harmonic_reference_error=harmonic))
        best=choose_candidates([candidate(g,.1,.3),candidate(other,.102,.1)],1)[0]
        self.assertIs(best['graph'],other)

    def test_trunk_after_branches_uses_complete_graph_on_both_sides(self):
        from physics_guided_operators import op_grow_forward_q_contour,op_grow_gate_matching_cascade_step
        trajectory=[dict(freq_ghz=f,r_opt=12,x_opt=3,region=[dict(r=12,x=3)]) for f in config.target_freqs()]
        for role in ('in','out'):
            with self.subTest(role=role):
                g=create_3port_input_skeleton(False) if role=='in' else create_3port_skeleton(False)
                (op_seed_gate_bias_ladder if role=='in' else op_seed_output_bias_ladder)(g)
                g.components['TL_main'].params['L']=24
                node,tail=split_trunk(g,'TL_main',.35,1);attach_stepped_stub(g,node,1)
                node,_=split_trunk(g,tail,.5,2);attach_stepped_stub(g,node,2)
                def correction(graph,*args,**kwargs):
                    self.assertEqual(sum('sis_root' in c for c in graph.components),2)
                    return .1
                with patch('target_guard.ensure_target',return_value=trajectory), \
                     patch('gate_target_guard.extract_gate_z_trajectory',return_value=dict(trajectory=trajectory)), \
                     patch('physics_guided_operators.prepare_junction_geometry'), \
                     patch('srft_synthesizer.refine_complete_network',side_effect=correction) as refine, \
                     patch('srft_synthesizer.synthesize_srft_output_cascade',side_effect=AssertionError('partial model')), \
                     patch('srft_synthesizer.synthesize_srft_gate_cascade',side_effect=AssertionError('partial model')):
                    ok,_=(op_grow_gate_matching_cascade_step(g,target_n_sections=5) if role=='in'
                          else op_grow_forward_q_contour(g,target_n_sections=5))
                self.assertTrue(ok)
                self.assertEqual(refine.call_count,1)

    def test_growth_attempts_branch_without_hb(self):
        class FakeEvaluator:
            def evaluate(self, graph):
                count = sum(any(k in cid for k in ('sis_root', 'sis_stub')) for cid in graph.components)
                value = .1 if count else .2
                return dict(dc_connected=True,isolation_db=-30,max_distance=value,
                    mean_distance=value,min_s21_db=-.1,min_matched_transfer_db=-.1,normalized_excess=1,
                    response={'points':[{'z_actual':[50,5]}]},harmonic_response=[{'freq_ghz':6.6,'z_actual':[20,10]}],
                    s_parameters={n: [0j] for n in ('s11','s21','s22','s31','s32','s33')})
        with patch('passive_growth.op_grow_forward_q_contour',return_value=(False,'budget')), \
             patch('passive_growth.refine_complete_network',return_value=.1), \
             patch('passive_growth.validate_geometry'), \
             patch('passive_growth.prepare_geometry_seed'), \
             patch('config.PASSIVE_GROWTH_MAX_STEPS',1):
            beam, history, stop, *_ = grow('out',[{'freq_ghz': 3.0}],FakeEvaluator())
        self.assertEqual(stop,'round_limit')
        self.assertTrue(any(item['action']=='trunk' for item in history))
        self.assertTrue(any(item['action']=='branch' and item['success'] for item in history))
        self.assertTrue(any(any(k in cid for k in ('sis_root', 'sis_stub')) for cid in beam[0]['graph'].components))
        self.assertTrue(any(item.get('selected') and item.get('dimensions') and item.get('reason') for item in history))

    def test_two_growth_steps_can_retain_a_second_branch(self):
        class FakeEvaluator:
            def evaluate(self, graph):
                count=sum(any(k in cid for k in ('sis_root', 'sis_stub')) for cid in graph.components)
                value=.3-.08*count
                return dict(dc_connected=True,isolation_db=-30,max_distance=value,mean_distance=value,
                    min_s21_db=-.1,min_matched_transfer_db=-.1,normalized_excess=1,
                    response={'points':[{'z_actual':[50,5]}]},harmonic_response=[{'freq_ghz':6.6,'z_actual':[20,10]}],
                    s_parameters={n:[0j] for n in ('s11','s21','s22','s31','s32','s33')})
        with patch('passive_growth.op_grow_forward_q_contour',return_value=(False,'budget')), \
             patch('passive_growth.refine_complete_network',return_value=.1), \
             patch('passive_growth.validate_geometry'), \
             patch('passive_growth.prepare_geometry_seed'), \
             patch('config.PASSIVE_GROWTH_MAX_STEPS',2):
            beam, *_ = grow('out',[{'freq_ghz':3.0}],FakeEvaluator())
        self.assertEqual(sum(any(k in cid for k in ('sis_root', 'sis_stub')) for cid in beam[0]['graph'].components),2)

    def test_source_tuner_uses_load_target_without_output_network(self):
        from gate_target_guard import source_netlist
        from load_pull.ads_loadpull_simulator import ADSLoadPullSimulator
        sim = object.__new__(ADSLoadPullSimulator)
        netlist = source_netlist(sim, 18+7j, 3.3, 12-4j, 'fixture')
        self.assertEqual(netlist.count('S_Port:Source_Tuner'),1)
        self.assertEqual(netlist.count('S_Port:Load_Tuner'),1)
        self.assertIn('Short:I_tee_probe',netlist)
        self.assertIn('RFpower=',netlist)
        self.assertNotIn('best_3port_circuit',netlist)

    def test_input_isolation_is_s32_and_no_hb_is_called(self):
        class FakeSP:
            def __init__(self,**kwargs):
                self.translator=SimpleNamespace(bias_rf_short=False)
                self.freqs=[kwargs['f_start_ghz'] + i*kwargs['f_step_ghz']
                            for i in range(len(config.target_freqs()))]
            def simulate(self, graph, run_id):
                n=len(config.target_freqs())
                return SimpleNamespace(success=True,freqs_ghz=self.freqs,
                    s11_complex=[0j]*n,s22_complex=[0j]*n,s21_complex=[.9+0j]*n,
                    s31_complex=[.1+0j]*n,s32_complex=[.01+0j]*n,s33_complex=[0j]*n,
                    s21_db=[-1.0]*n)
        points=[dict(freq_ghz=f,region=[dict(r=50.0,x=0.0)]) for f in config.target_freqs()]
        g=create_3port_input_skeleton(False)
        op_seed_gate_bias_ladder(g)
        with patch('passive_growth.ADSSimulator',FakeSP),patch('passive_growth.validate_geometry'), \
             patch('passive_growth.validate_graph_junctions'), \
             patch('ads_hb_simulator.ADSHBSimulator',side_effect=AssertionError('HB should not run')):
            result=PassiveEvaluator('in',points).evaluate(g)
        self.assertEqual(result['isolation_parameter'],'S32')
        self.assertAlmostEqual(result['isolation_db'],-40)
        self.assertAlmostEqual(result['max_distance'],0)

    def test_ads_parser_reads_s32_and_s33(self):
        from ads_simulator import ADSSimulator
        from tempfile import TemporaryDirectory
        rows=['Dependent number of variables: 12']
        values=['(0.1,0)','(0.2,0)','(0.3,0)','(0.4,0)','(0.5,0)',
                '(0.6,0)','(0.7,0)','(0.8,0)','(0.9,0)','(0,0)','(0,0)','(0,0)']
        for i,f in enumerate(config.target_freqs()):
            rows.append(f'{i}: {f*1e9}')
            rows.extend(values)
        class Process:
            returncode=0
            def __init__(self,cmd,cwd=None,**kwargs):
                self.dump='dsdump' in cmd[0].lower()
                if not self.dump:
                    (Path(cwd)/(cmd[1]+'.ds')).touch()
            def communicate(self,timeout):
                return ('\n'.join(rows) if self.dump else '', '')
        with TemporaryDirectory() as tmp, patch('ads_simulator.ensure_license'), \
             patch('ads_simulator.subprocess.Popen',side_effect=Process):
            fs=config.target_freqs()
            sim=ADSSimulator(work_dir=tmp,f_start_ghz=fs[0],f_stop_ghz=fs[-1],
                             f_step_ghz=fs[1]-fs[0],target_band=config.TARGET_BAND,clean_temp=False)
            result=sim.simulate(create_3port_skeleton(),run_id='fixture')
        self.assertTrue(result.success,result.error_msg)
        self.assertEqual(result.s32_complex,[.8+0j]*len(fs))
        self.assertEqual(result.s33_complex,[.9+0j]*len(fs))

    def test_solver_budget_stops_before_calling_ads(self):
        from ads_simulator import ADSSimulator, PassiveBudgetExhausted, set_passive_budget
        sim=object.__new__(ADSSimulator)
        try:
            set_passive_budget(0)
            with patch('ads_simulator.subprocess.Popen',side_effect=AssertionError('must not launch')):
                with self.assertRaises(PassiveBudgetExhausted):
                    sim.simulate(create_3port_skeleton())
        finally:
            set_passive_budget(None)

    def test_joint_pair_selection_checks_all_combinations(self):
        import pipeline_stage3_joint as joint
        from tempfile import TemporaryDirectory
        calls=[]
        def evaluate(in_text,out_text,work_dir,run_id):
            calls.append((in_text,out_text))
            score=float(in_text)+float(out_text)
            metrics=dict(pae_mean=score,pae_min=60,pout_min=41,stability_gap=0,isolation={})
            return dict(success=True,hb_metrics=metrics,objective={'rank':[0,0,-score]},
                        pae_mean=score,pae_min=60,pout_min=41)
        with TemporaryDirectory() as tmp, patch.object(joint,'_eval_joint_circuit',side_effect=evaluate):
            folder=Path(tmp)
            inputs=[];outputs=[]
            for value in ('1','2'):
                p=folder/('i'+value);p.write_text(value);inputs.append(str(p))
                p=folder/('o'+value);p.write_text(value);outputs.append(str(p))
            winner=joint._choose_joint_start(inputs,outputs,str(folder))
            self.assertEqual(winner,(inputs[1],outputs[1]))
            self.assertEqual(len(calls),4)

    def test_parallel_stage_failure_stops_other_process_tree(self):
        import pipeline_launch as launch
        from tempfile import TemporaryDirectory
        class Process:
            def __init__(self,pid,code): self.pid,self.code=pid,code
            def poll(self): return self.code
            def wait(self):
                if self.code is None: self.code=-15
                return self.code
            def terminate(self): self.code=-15
            @property
            def returncode(self): return self.code
        failed,other=Process(10001,1),Process(10002,None)
        stages=[dict(n=1,script='a.py',summary='a.json',done=lambda:False),
                dict(n=2,script='b.py',summary='b.json',done=lambda:False)]
        with TemporaryDirectory() as tmp, patch.object(launch,'CURRENT_DIR',tmp), \
             patch.object(launch.subprocess,'Popen',side_effect=[failed,other]), \
             patch.object(launch.subprocess,'run') as kill:
            with self.assertRaisesRegex(RuntimeError,'阶段1失败'):
                launch._run_parallel_passive(stages,[])
            if launch.os.name=='nt':
                self.assertTrue(any('10002' in call.args[0] for call in kill.call_args_list))
            else:
                self.assertEqual(other.returncode,-15)

    def test_force_all_rechecks_targets_before_parallel_stages(self):
        import pipeline_launch as launch
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace

        events=[]
        harmonic_scan = SimpleNamespace(scan_harmonic_pull=lambda **kw: events.append(('harmonic', kw)))
        def load(**kwargs): events.append(('load',kwargs.get('force_rescan')))
        def source(**kwargs): events.append(('source',kwargs.get('force_rescan')))
        with TemporaryDirectory() as tmp, patch.object(launch, 'CURRENT_DIR', tmp), \
             patch.object(sys,'argv',['pipeline_launch.py','--force-all','--version','v40']), \
             patch.dict(sys.modules, {'scan_harmonic_pull':harmonic_scan}), \
             patch('license_manager.ensure_license'),patch('target_guard.ensure_target',side_effect=load), \
             patch('gate_target_guard.extract_gate_z_trajectory',side_effect=source), \
             patch.object(launch,'_run_parallel_passive',side_effect=lambda *a:events.append(('parallel',True))), \
             patch.object(launch,'_run_script'),patch.object(launch,'_write_status'), \
             patch.object(launch,'_render_all_pipeline_structures'),patch.object(launch,'_archive_existing_results'), \
             patch.object(config,'ALGORITHM_VERSION',config.ALGORITHM_VERSION), \
             patch.dict(launch.os.environ,{},clear=False):
            launch.main()
            self.assertTrue((Path(tmp)/'work/pipeline_timing_profile.json').is_file())
        self.assertEqual(events,[('load',False),('source',False),('parallel',True)])

    def test_stage_saves_passive_candidates_without_hb(self):
        import json
        import passive_growth
        from tempfile import TemporaryDirectory
        graph=create_3port_skeleton(False)
        op_seed_output_bias_ladder(graph)
        response=dict(points=[dict(freq_ghz=f,z_actual=[50,0],distance=0) for f in config.target_freqs()])
        metrics=dict(response=response,normalized_excess=0,dc_connected=True,dc_feed_resistance_ohm=.01,
                     isolation_db=-30,isolation_parameter='S31',min_s21_db=-.1,min_matched_transfer_db=-.1)
        beam=[dict(graph=graph,metrics=metrics,action='retained',parent=None)]
        def finish(summary,networks,goals):
            summary.update(state='DONE',performance_pass=True)
        with TemporaryDirectory() as tmp, patch('target_guard.ensure_target',return_value=[{}]), \
             patch.object(passive_growth,'grow',return_value=(beam,[],'passive_targets_met',{})), \
             patch('version_manager.finish_result',side_effect=finish), \
             patch('circuit_schematic_renderer.render_stage_candidate') as render, \
             patch('ads_hb_simulator.ADSHBSimulator',side_effect=AssertionError('HB should not run')):
            passive_growth.run_stage('out',out_dir=tmp,version='test')
            summary=json.loads((Path(tmp)/'output_summary.json').read_text(encoding='utf8'))
            self.assertEqual(summary['design'],'passive_growth')
            self.assertTrue((Path(tmp)/'best_3port_circuit.net').is_file())
            self.assertEqual(len(summary['candidates']),1)
            self.assertEqual(summary['structure_figure']['state'],'DONE')
            self.assertEqual(render.call_count,1)

    def test_stage_persists_events_before_interruption(self):
        import json
        import passive_growth
        from tempfile import TemporaryDirectory
        def interrupt(role,target,on_event,**_):
            on_event(dict(generation=1,action='branch',success=False,detail='geometry'))
            raise RuntimeError('simulated interruption')
        with TemporaryDirectory() as tmp, patch('target_guard.ensure_target',return_value=[{}]), \
             patch.object(passive_growth,'grow',side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError,'simulated interruption'):
                passive_growth.run_stage('out',out_dir=tmp,version='test')
            paths=list(Path(tmp).glob('growth_history_*.jsonl'))
            self.assertEqual(len(paths),1)
            events = [json.loads(line) for line in paths[0].read_text(encoding='utf8').splitlines()]
            self.assertEqual([item['action'] for item in events], ['stage_start','branch','stage_error','stage_stop'])
            self.assertEqual(events[1]['detail'], 'geometry')
            self.assertEqual(events[-1]['status'], 'stage_error')


if __name__ == '__main__':
    unittest.main()
