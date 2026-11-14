"""Regression cases for the shared geometry and result contracts; no solver calls."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from shapely.geometry import box,Polygon

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core')]
import config
from board_geometry import (network_layout,prepare_geometry_seed,validate_geometry,
    validate_copper_segments,geometry_step,apply_board_fillets,validate_port_contacts)
from network_contract import graph_from_netlist,band_average
from circuit_graph import create_3port_skeleton,create_3port_input_skeleton
from ads_translator import ADSNetlistTranslator
from version_manager import finish_result,reusable_result


class Contracts(unittest.TestCase):
    def test_initial_skeletons(self):
        for role,graph in [('out',create_3port_skeleton()),('in',create_3port_input_skeleton())]:
            validate_geometry(graph,role)
            ADSNetlistTranslator().generate_elements(graph)

    def test_observed_collision_and_feasible_step(self):
        path=ROOT/'tests/fixtures/overlapping_output.net'
        graph=graph_from_netlist(path.read_text(encoding='utf8'),'out')
        # The historical bad graph must be detected; valid regenerated results may replace it.
        try: validate_geometry(graph,'out')
        except ValueError as exc: self.assertIn('TL_sis_pad',str(exc))
        prepare_geometry_seed(graph,'out');validate_geometry(graph,'out')
        trial=graph.clone()
        root=next(c for c in trial.components if 'sis_root' in c)
        graph.components[root].params['L']+=1
        trial.components[root].params['L']=config.TL_DIMENSION_RESOLUTION_MM
        with self.assertRaises(ValueError): validate_geometry(trial,'out')
        accepted=geometry_step(graph,trial,'out')
        self.assertIsNotNone(accepted);validate_geometry(accepted,'out')
        self.assertGreater(accepted.components[root].params['L'],trial.components[root].params['L'])

    def test_spacing_and_unintended_shared_node_overlap(self):
        graph=SimpleNamespace(comp_to_nets={'a':['x','y'],'b':['z','w']},net_to_comps={},components={})
        gap=config.COPPER_MIN_CLEARANCE_MM
        validate_copper_segments(graph,{'a':box(0,0,1,1),'b':box(1+gap,0,2,1)},{},{},set())
        with self.assertRaises(ValueError):
            validate_copper_segments(graph,{'a':box(0,0,1,1),'b':box(1+gap/2,0,2,1)},{},{},set())
        graph.comp_to_nets['b']=['y','w']
        with self.assertRaisesRegex(ValueError,'接头区域外'):
            validate_copper_segments(graph,{'a':box(0,0,2,1),'b':box(1,0,3,1)},
                {'y':(1,0)},{'y':box(.9,-.5,1.1,.5)},set())

    def test_fillets_preserve_holes_and_ports(self):
        graph=create_3port_skeleton()
        net=network_layout(graph,'out',lumped_pads=False)
        validate_port_contacts(net)
        board=dict(networks=[net],polygons=net['polygons'])
        apply_board_fillets(board);validate_port_contacts(net)
        ring=Polygon([(0,0),(8,0),(8,8),(0,8)],holes=[[(3,3),(5,3),(5,5),(3,5)]])
        net=dict(graph=graph,ports=[],polygons=[ring])
        apply_board_fillets(dict(networks=[net],polygons=[ring]))
        self.assertEqual(len(net['polygons'][0].interiors),1)
        self.assertAlmostEqual(Polygon(net['polygons'][0].interiors[0]).area,4)

    def test_fillets_preserve_open_stub_end(self):
        from shapely.geometry import LineString
        from shapely.ops import unary_union
        graph=SimpleNamespace(net_to_comps={'open':['TL_sis_root_1']},
                              components={'TL_sis_root_1':SimpleNamespace(comp_type='TL',params={'W':1.0})})
        copper=unary_union([box(0,-1,10,1),box(4.5,-5,5.5,0)])
        edge=LineString([(4.5,-5),(5.5,-5)])
        net=dict(graph=graph,ports=[],polygons=[copper],coords={'open':(5,-5)})
        board=dict(networks=[net],polygons=[copper])
        apply_board_fillets(board)
        self.assertTrue(net['polygons'][0].boundary.buffer(1e-7).covers(edge))
        self.assertAlmostEqual(board['fillet_radius_mm'],.30)

    def test_status_and_provenance(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as temp:
            path=Path(temp)/'network.net'
            path.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_skeleton()),encoding='utf8')
            data=finish_result({},[('out',path)],[('power',39,'>=',40.5,'required')])
            self.assertEqual(data['state'],'DONE');self.assertFalse(data['performance_pass'])
            self.assertTrue(reusable_result(data))
            path.write_text(path.read_text(encoding='utf8')+'\n;changed',encoding='utf8')
            self.assertFalse(reusable_result(data))
        self.assertFalse(reusable_result({'state':'DONE'}))
        self.assertAlmostEqual(band_average([1,2,4],[10,20,40]),25)

    def test_bad_joint_vector_never_calls_ads(self):
        import pipeline_stage3_joint as stage
        inn=ADSNetlistTranslator().generate_sparam_netlist(create_3port_input_skeleton())
        out=(ROOT/'tests/fixtures/overlapping_output.net').read_text(encoding='utf8')
        graph=graph_from_netlist(out,'out');prepare_geometry_seed(graph,'out')
        root=next(c for c in graph.components if 'sis_root' in c)
        graph.components[root].params['L']=config.TL_DIMENSION_RESOLUTION_MM
        out=ADSNetlistTranslator().generate_sparam_netlist(graph)
        with patch.object(stage,'evaluate_joint_hb',side_effect=AssertionError('ADS was reached')) as solver:
            result=stage._eval_joint_circuit(inn,out,str(ROOT/'work'))
            self.assertFalse(result['success']);solver.assert_not_called()

    def test_real_solver_failure_propagates(self):
        import pipeline_stage3_joint as stage
        inn=ADSNetlistTranslator().generate_sparam_netlist(create_3port_input_skeleton())
        out=ADSNetlistTranslator().generate_sparam_netlist(create_3port_skeleton())
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as work:
            with patch.object(stage,'evaluate_joint_hb',side_effect=RuntimeError('solver failed')):
                with self.assertRaisesRegex(RuntimeError,'solver failed'):
                    stage._eval_joint_circuit(inn,out,work)


    def test_hfss_script_retains_void_subtraction(self):
        from pipeline_stage4_em_filleted import write_hfss_script
        ring=Polygon([(0,0),(8,0),(8,8),(0,8)],holes=[[(3,3),(5,3),(5,5),(3,5)]])
        net=dict(role='out',ports=[],polygons=[ring],ground_pads=[])
        board=dict(networks=[net],polygons=[ring],bounds=ring.bounds,name='Void_Test')
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as work:
            script,_=write_hfss_script(board,work)
            data=json.loads((Path(work)/'board_geometry.json').read_text(encoding='utf8'))
            self.assertEqual(len(data['holes'][0]),1)
            content=script.read_text(encoding='utf8');self.assertIn('editor.Subtract',content)
            compile(content,str(script),'exec')

    def test_wide_branch_still_meets_main_edge(self):
        from network_contract import junctions
        graph=create_3port_skeleton()
        junction=junctions(graph)[0]
        for cid,c in graph.components.items():
            if c.comp_type=='TL' and 'bias' not in cid: c.params['W']=1.2
        graph.components[junction['branch']].params['W']=2
        for cid in junction['main']:
            graph.components[cid].params['L']=max(graph.components[cid].params['L'],1+config.COPPER_MIN_CLEARANCE_MM)
        net=network_layout(graph,'out',lumped_pads=False)
        validate_port_contacts(net)
        self.assertEqual(len(net['polygons']),1)

    def test_full_stability_archive(self):
        import pipeline_stage2_input as stage
        block=lambda i,f:f'{i}: {f*1e9}\n(0.1,0)\n(0.01,0)\n(2,0)\n(0.2,0)\n\n\n'
        dump=''.join(block(i,f) for i,f in enumerate([2.6,3.3,4.0]))
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as work:
            inn=Path(work)/'in.net';out=Path(work)/'out.net'
            inn.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_input_skeleton()),encoding='utf8')
            out.write_text(ADSNetlistTranslator().generate_sparam_netlist(create_3port_skeleton()),encoding='utf8')
            def run(args,**kwargs):
                if 'dsdump' in args[0].lower(): return SimpleNamespace(returncode=0,stdout=dump,stderr='')
                Path(kwargs['cwd'],'joint_stability.ds').write_bytes(b'test dataset')
                return SimpleNamespace(returncode=0,stdout='',stderr='')
            with patch.object(stage,'MY_OPT_DIR',work),patch.object(stage,'ensure_license'),patch.object(stage.subprocess,'run',side_effect=run):
                data=stage.evaluate_joint_stability(str(inn),str(out),2.6,4,.7)
            self.assertEqual(data['total_points'],3)
            self.assertEqual(data['points'][0]['s_complex']['s12'],[.01,0])
            self.assertEqual(data['failed_frequencies_ghz'],[])
            self.assertTrue(Path(data['raw_dataset']).is_file())
            self.assertTrue(Path(data['raw_dump']).is_file())


if __name__=='__main__': unittest.main()
