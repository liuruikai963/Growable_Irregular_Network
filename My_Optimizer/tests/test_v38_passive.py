"""版本38电路拓扑与角色锁定离线检查，不调用 ADS/HFSS。"""
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core')]
import config
from ads_translator import ADSNetlistTranslator
from circuit_graph import add_fixed_interfaces,create_3port_input_skeleton,create_3port_skeleton
from network_contract import graph_from_netlist,port_net,source_targets_at_gate,refresh_netlist_junctions
from passive_growth import dc_feed_resistance
from physics_guided_operators import op_grow_gate_matching_cascade_step
from trunk_predictor import search_first_trunk_dimensions
from pipeline_stage3_joint import _build_tunable_interface
from passive_growth import grow


class Version38Passive(unittest.TestCase):
    def setUp(self):
        self.points=[dict(freq_ghz=f,r_opt=25,x_opt=0,region=[dict(r=25,x=0)]) for f in config.target_freqs()]

    def test_open_stub_width_uses_original_optimization_bounds(self):
        from microstrip import parameter_bounds, validate_dimensions
        for name in ('TL_sis_stub_6','TL_sis_root_1','TL_sis_pad_2','TL_dstub_top_3'):
            self.assertEqual(parameter_bounds(6.434,'W',comp_id=name),(1.0,30.0))
            self.assertEqual(parameter_bounds(8.0,'L',comp_id=name),(1.0,30.0))
            validate_dimensions(6.434,8.0,comp_id=name)
        for name in ('TL_main','TL_fwd_7','TL_bias','TL_bias_trap'):
            self.assertEqual(parameter_bounds(6.0,'W',comp_id=name)[1],30.0)
            validate_dimensions(6.0,8.0,comp_id=name)
        validate_dimensions(6.0,.001,comp_id='TL_sis_root_probe',is_virtual=True)

    def test_input_first_trunk_and_rc_order(self):
        g=create_3port_input_skeleton(False,(2,3))
        self.assertIn(port_net(g,'gate'),g.comp_to_nets['TL_main'])
        self.assertIn('net_rc_device',g.comp_to_nets['TL_main'])
        self.assertEqual(set(g.comp_to_nets['R_Stab']),set(g.comp_to_nets['C_Stab']))
        self.assertEqual(set(g.comp_to_nets['R_Stab']),{'net_tee11','net_rc_device'})
        with patch('gate_target_guard.extract_gate_z_trajectory',return_value={'trajectory':self.points}):
            ok,_=op_grow_gate_matching_cascade_step(g,local_max_evals=None)
        self.assertTrue(ok)
        second=next(cid for cid in g.components if cid.startswith('TL_in_cascade'))
        self.assertEqual(set(g.comp_to_nets[second]),{'net_tee11','net_src_rf'})
        self.assertIn('net_src_rf',g.comp_to_nets['C_Block_In'])

    def test_capacitor_does_not_extend_interface_copper(self):
        from board_geometry import network_layout
        from shapely.geometry import Point
        g=add_fixed_interfaces(create_3port_input_skeleton(),'in')
        layout=network_layout(g,'in')
        a,b=g.comp_to_nets['C_Block_In']
        x1,y1=layout['coords'][a];x2,y2=layout['coords'][b]
        near_interface=Point(x1+.05*(x2-x1),y1+.05*(y2-y1))
        self.assertFalse(any(poly.covers(near_interface) for poly in layout['polygons']))
        self.assertAlmostEqual(abs(x2-x1),2*config.EM_PAD_LENGTH_MM+config.EM_PAD_GAP_MM)

    def test_bias_position_and_fixed_interfaces_survive_netlist(self):
        for role,g in [('in',create_3port_input_skeleton()),('out',create_3port_skeleton())]:
            anchor='net_tee11' if role=='in' else 'N_main_rf'
            self.assertIn(anchor,g.comp_to_nets['TL_bias'])
            add_fixed_interfaces(g,role)
            self.assertIsNotNone(dc_feed_resistance(g,role))
            restored=graph_from_netlist(ADSNetlistTranslator().generate_sparam_netlist(g),role)
            fixed=[c for c in restored.components.values() if c.params.get('interface_role')]
            self.assertEqual(len(fixed),3)
            self.assertTrue(all(c.is_locked and c.params['W']==1.6 and c.params['L']==1.6 for c in fixed))

    def test_bypass_branch_connectivity_and_schematic(self):
        from board_geometry import network_layout
        sys.path.insert(0,str(ROOT/'tools'))
        from circuit_schematic_renderer import CircuitSchematicRenderer
        for role,g in [('in',create_3port_input_skeleton()),('out',create_3port_skeleton())]:
            add_fixed_interfaces(g,role)
            def component(kind):
                return next(cid for cid,c in g.components.items() if c.params.get('interface_role')==f'{role}_{kind}_interface')
            feed,stub=component('bias'),component('bypass')
            junction=(set(g.comp_to_nets[feed]) & set(g.comp_to_nets[stub])).pop()
            self.assertIn(junction,g.comp_to_nets['TL_bias'])
            self.assertNotIn(port_net(g,'bias'),g.comp_to_nets[stub])
            cap=next(cid for cid,c in g.components.items() if c.comp_type=='C' and 'bypass' in cid.lower())
            self.assertEqual(len(set(g.comp_to_nets[cap]) & set(g.comp_to_nets[stub])),1)
            text=ADSNetlistTranslator().generate_sparam_netlist(g)
            self.assertEqual(text.count('MTEE_ADS:'),2)
            lines={fields[0]:fields for line in text.splitlines() if (fields:=line.split()) and ':' in fields[0]}
            stub_nodes=lines['MLIN:'+stub][1:3]
            feed_nodes=lines['MLIN:'+feed][1:3]
            tee=next(fields for name,fields in lines.items() if name.startswith('MTEE_ADS:')
                     and fields[3] in stub_nodes)
            self.assertIn(tee[2],feed_nodes)
            self.assertIn(tee[1],lines['MLIN:TL_bias'][1:3])
            self.assertTrue(any('W1=0.800000' in x for x in tee))
            self.assertTrue(any('W2=1.600000' in x for x in tee))
            self.assertTrue(any('W3=1.600000' in x for x in tee))
            restored=graph_from_netlist(text,role)
            layout=network_layout(restored,role)
            self.assertIn(stub,layout['segments'])
            with tempfile.TemporaryDirectory() as folder:
                CircuitSchematicRenderer(dpi=40).render_from_graph(g,str(Path(folder)/'figure.png'))

    def test_initial_input_tee_connects_rc_block_and_bias_separately(self):
        g=create_3port_input_skeleton(True,(2,3))
        text=ADSNetlistTranslator().generate_elements(g)
        lines={line.split()[0]:line.split() for line in text.splitlines()}
        tee=lines['MTEE_ADS:Tee_0']
        block=lines['C:C_Block_In'];r=lines['R:R_Stab'];c=lines['C:C_Stab'];bias=lines['MLIN:TL_bias']
        self.assertEqual(block[2],tee[2])
        self.assertEqual(r[1],tee[1]);self.assertEqual(c[1],tee[1])
        self.assertEqual(bias[1],tee[3])
        self.assertEqual(len(set(tee[1:4])),3)

    def test_input_bias_tee_tracks_width_across_stability_rc_after_cma(self):
        g=create_3port_input_skeleton(True,(2,3))
        g.components['TL_main'].params['W']=4.012
        with patch('gate_target_guard.extract_gate_z_trajectory',return_value={'trajectory':self.points}):
            self.assertTrue(op_grow_gate_matching_cascade_step(g,local_max_evals=None)[0])
        cascade=next(cid for cid in g.components if cid.startswith('TL_in_cascade'))
        g.components[cascade].params['W']=1.684
        add_fixed_interfaces(g,'in')
        text=ADSNetlistTranslator().generate_sparam_netlist(g)
        for candidate in (text,refresh_netlist_junctions(text,'in')):
            lines={line.split()[0]:line.split() for line in candidate.splitlines() if line.split()}
            resistor=lines['R:R_Stab']
            tee=next(fields for name,fields in lines.items() if name.startswith('MTEE_ADS:') and fields[1] in resistor[1:3])
            self.assertIn('W1=4.012000',tee)
            self.assertIn('W2=1.684000',tee)
            self.assertIn('W3=0.800000',tee)

    def test_input_trunk_probe_tee_keeps_external_probe_port(self):
        from circuit_graph import ComponentNode
        g=create_3port_input_skeleton(True,(2,3))
        for cid in ('C_Block_In','P_Source','P_Gate'):
            g.components[cid].is_locked=False;g.remove_component(cid)
        for cid,node in [('P1','net_P_Gate'),('P2','net_tee11')]:
            g.add_component(ComponentNode(cid,'Port',{'Z0':50},is_locked=True));g.connect(cid,node)
        lines={line.split()[0]:line.split() for line in ADSNetlistTranslator().generate_elements(g).splitlines()}
        tee=lines['MTEE_ADS:Tee_0']
        self.assertIn('N_P2',tee[1:4])
        self.assertNotEqual(lines['R:R_Stab'][1],'N_P2')
        self.assertEqual(lines['R:R_Stab'][1],lines['C:C_Stab'][1])

    def test_fixed_interfaces_are_not_cma_variables(self):
        with tempfile.TemporaryDirectory() as folder:
            paths=[]
            for role,g in [('in',create_3port_input_skeleton()),('out',create_3port_skeleton())]:
                add_fixed_interfaces(g,role)
                p=Path(folder)/(role+'.net');p.write_text(ADSNetlistTranslator().generate_sparam_netlist(g),encoding='utf8')
                paths.append(str(p))
            interface=_build_tunable_interface(*paths)
            fixed={(role,x['name']) for role,key in [('in','in_mlins'),('out','out_mlins')]
                   for x in interface[key] if x['fixed_interface']}
            self.assertEqual(len(fixed),6)
            self.assertFalse(fixed.intersection((m['role'],m['name']) for m in interface['var_meta']))
            text=Path(paths[0]).read_text(encoding='utf8')
            refreshed=refresh_netlist_junctions(text,'in')
            self.assertIn('MTEE_ADS:',refreshed)
            self.assertEqual(sum('interface_role=' in line for line in refreshed.splitlines()),3)

    def test_first_probe_contains_rc_and_checks_324_candidates(self):
        class Sim:
            def simulate(self,g,run_id):
                self.graph=g
                return SimpleNamespace(success=True,freqs_ghz=list(config.target_freqs()),s11_complex=[0j]*5)
        simulator=Sim();g=create_3port_input_skeleton(False,(1.6,1.6));add_fixed_interfaces(g,'in')
        result=search_first_trunk_dimensions(g,'in',source_targets_at_gate(self.points),simulator)
        self.assertIn('R_Stab',simulator.graph.components)
        self.assertIn('C_Stab',simulator.graph.components)
        self.assertIn('C_Block_In',simulator.graph.components)
        self.assertNotIn('TL_main',simulator.graph.components)
        roles=[c.params.get('interface_role') for c in simulator.graph.components.values()]
        self.assertIn('in_rf_interface',roles)
        self.assertNotIn('in_bias_interface',roles)
        self.assertEqual(result['numeric_search_count'],324)
        self.assertEqual(result['probe_calls'],1)

    def test_source_target_shift_is_series_rc(self):
        p=self.points[2];shifted=source_targets_at_gate([p])[0]['region'][0]
        z=1/(1/config.IN_R_STAB_OHM+1j*2*math.pi*p['freq_ghz']*1e9*config.IN_C_STAB_PF*1e-12)
        self.assertAlmostEqual(shifted['r'],p['region'][0]['r']+z.real)
        self.assertAlmostEqual(shifted['x'],p['region'][0]['x']+z.imag)

    def test_growth_seed_handoff_includes_interfaces(self):
        class Sim:
            def simulate(self,g,run_id):
                return SimpleNamespace(success=True,freqs_ghz=list(config.target_freqs()),
                                       s11_complex=[0j]*5,s22_complex=[0j]*5)
        class Evaluator:
            target_sim=Sim()
            def __init__(self,points): self.target=points
            def evaluate(self,g):
                return dict(dc_connected=True,dc_feed_resistance_ohm=.01,isolation_db=-30,
                    max_distance=.1,mean_distance=.1,min_matched_transfer_db=-.2,normalized_excess=1)
        def bias(g,role,target,evaluator,tune,on_event):
            from bias_growth import _insert
            g=_insert(g,role,1.5,5)
            return g,evaluator.evaluate(g),[]
        with patch.object(config,'PASSIVE_GROWTH_MAX_STEPS',0),patch('bias_growth.grow_bias',side_effect=bias), \
             patch('passive_growth.refine_complete_network',return_value=float('inf')):
            for role in ('in','out'):
                pts=source_targets_at_gate(self.points) if role=='in' else self.points
                beam,history,_,_=grow(role,self.points,evaluator=Evaluator(pts))
                self.assertEqual(len(beam),1)
                self.assertEqual(sum(bool(c.params.get('interface_role')) for c in beam[0]['graph'].components.values()),3)
                self.assertEqual(next(x for x in history if x['action']=='seed_search')['numeric_search_count'],324)


if __name__=='__main__': unittest.main()
