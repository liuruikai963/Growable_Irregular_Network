"""Regressions for missing tee copper, filled holes and stale figure sources; no solvers."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core'),str(ROOT/'tools')]
import matplotlib.pyplot as plt
from shapely.geometry import Polygon
from shapely.ops import unary_union
from board_geometry import draw_copper_polygons,network_layout
from circuit_schematic_renderer import CircuitSchematicRenderer
from stage4_plotter import generate_stage4_plots,plot_stage4_power_sweep

STEPPED_OUTPUT='''Port:P1 A 0 Num=1 Z=14
Port:P2 OUT 0 Num=2 Z=50
Port:P3 B 0 Num=3 Z=50
C:C_Block R OUT C=15 pF
C:C_Bypass B 0 C=15 pF
MLIN:TL_main J0_P2 J1_P1 W=5 mm L=5 mm
MLIN:TL_bridge J1_P2 R W=3.7 mm L=5 mm
MLIN:TL_bias J0_P3 B W=0.5 mm L=8 mm
MLIN:TL_sis_root J1_P3 M W=1.1 mm L=3 mm
MLIN:TL_sis_pad M OPEN W=3.6 mm L=2 mm
MTEE_ADS:Tee_0 A J0_P2 J0_P3 W1=5 mm W2=5 mm W3=0.5 mm
MTEE_ADS:Tee_1 J1_P1 J1_P2 J1_P3 W1=5 mm W2=3.7 mm W3=1.1 mm
'''


def sweep_fixture(freqs=(2.6,4)):
    runs=[]
    for f in freqs:
        pin=[0,30];pout=[15,40];pdc=[7,20];accepted=[.0005,.5]
        runs.append(dict(freq_ghz=f,pin=pin,pout=pout,pdc=pdc,pin_accepted_w=accepted,
            gain=[a-b for a,b in zip(pout,pin)],pae=[100*(10**((a-30)/10)-b)/c for a,b,c in zip(pout,accepted,pdc)]))
    return dict(freqs_ghz=list(freqs),pin_dbm=[0,30],runs=runs,hb_order=4)


class FigureConsistency(unittest.TestCase):
    def test_schematic_tees_preserve_netlist_instances_and_do_not_invent_models(self):
        renderer = CircuitSchematicRenderer()
        self.assertEqual(renderer._parse_tees('MLIN:TL A B W=1 L=2'), [])
        tees = renderer._parse_tees(STEPPED_OUTPUT)
        self.assertEqual([c.comp_id for c in tees], ['Tee_0', 'Tee_1'])
        self.assertEqual(tees[1].params['ports'], ['J1_P1', 'J1_P2', 'J1_P3'])
        self.assertEqual(tees[1].params['W2'], 3.7)
        self.assertEqual(tees[1].params['attached'], ['TL_main', 'TL_bridge', 'TL_sis_root'])

    def test_stepped_tee_picture_uses_shared_copper_and_raw_lengths(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'output.net';source.write_text(STEPPED_OUTPUT,encoding='utf8')
            renderer=CircuitSchematicRenderer(dpi=40)
            comps,_=renderer.parse_netlist_file(str(source))
            main=next(c for c in comps if c.comp_id=='TL_main')
            self.assertEqual(main.params['netlist_L'],5)
            self.assertGreater(main.params['L'],5)
            expected=unary_union(network_layout(STEPPED_OUTPUT,'out')['polygons'])
            with patch('board_geometry.draw_copper_polygons',wraps=draw_copper_polygons) as draw,patch('matplotlib.pyplot.savefig') as save:
                renderer.render_from_file(str(source),str(Path(temp)/'out.png'))
            displayed=unary_union(draw.call_args_list[0].args[1])
            self.assertAlmostEqual(displayed.symmetric_difference(expected).area,0)
            self.assertEqual(save.call_args.kwargs['metadata']['SourceSHA256'],hashlib.sha256(source.read_bytes()).hexdigest())
            from circuit_graph import create_3port_skeleton
            with patch('matplotlib.pyplot.savefig'):
                renderer.render_from_graph(create_3port_skeleton(),str(Path(temp)/'skeleton.png'))

    def test_copper_hole_remains_visibly_empty(self):
        ring=Polygon([(0,0),(8,0),(8,8),(0,8)],holes=[[(3,3),(5,3),(5,5),(3,5)]])
        fig,ax=plt.subplots(figsize=(2,2),dpi=80)
        draw_copper_polygons(ax,[ring],fc='#d89a47',ec='none')
        ax.set(xlim=(-1,9),ylim=(-1,9));fig.canvas.draw()
        pixels=fig.canvas.buffer_rgba();height=fig.canvas.get_width_height()[1]
        def rgb(point):
            x,y=ax.transData.transform(point)
            return tuple(pixels[int(height-y),int(x),c] for c in range(3))
        self.assertEqual(rgb((4,4)),(255,255,255))
        self.assertNotEqual(rgb((1,1)),(255,255,255))
        plt.close(fig)

    def test_stage4_ignores_unverified_cache_and_rejects_changed_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);stage3=root/'03_joint_evaluation';folder=root/'04_em_filleted_validation';attempt=folder/'attempt'
            stage3.mkdir();attempt.mkdir(parents=True)
            digest={}
            for role in ('input','output'):
                p=stage3/f'best_joint_{role}_circuit.net';p.write_text(role,encoding='utf8')
                digest[role+'_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
            snp=attempt/'Filleted_Stepped_3Port.s3p';snp.write_text('saved S3P',encoding='utf8')
            geometry={'polygons':[],'holes':[],'ports':[]}
            for base in (attempt,folder): (base/'board_geometry.json').write_text(json.dumps(geometry),encoding='utf8')
            points=[dict(freq_ghz=f,pin_dbm=30,pae=60,pout=40,gain=10,pdc=15) for f in (2,3)]
            summary=dict(state='DONE',solver_valid=True,geometry_scope='output_only_3port',run_dir=str(attempt),results=points,freqs_ghz=[2,3],fingerprint=digest,sparameter_sha256=hashlib.sha256(snp.read_bytes()).hexdigest())
            (folder/'em_filleted_summary.json').write_text(json.dumps(summary),encoding='utf8')
            (attempt/'ads_points.json').write_text(json.dumps(points),encoding='utf8')
            (folder/'em_dynamic_curves.json').write_text('{"unverified": "old sweep"}',encoding='utf8')
            sweep=sweep_fixture((2,3));sweep['source_summary_sha256']=hashlib.sha256((folder/'em_filleted_summary.json').read_bytes()).hexdigest()
            for index,run in enumerate(sweep['runs']):
                for key in ('netlist','dataset'):
                    raw=attempt/f'{index}.{key}';raw.write_text('fixture')
                    run[key]=str(raw);run[key+'_sha256']=hashlib.sha256(raw.read_bytes()).hexdigest()
            (folder/'em_power_sweep.json').write_text(json.dumps(sweep))
            with patch('stage4_plotter.plot_stage4_power_sweep') as response,patch('stage4_plotter.plot_filleted_em_layout'):
                generate_stage4_plots(folder)
                self.assertEqual(response.call_args.args[0]['runs'],sweep['runs'])
                Path(sweep['runs'][0]['dataset']).write_text('changed dataset')
                with self.assertRaisesRegex(ValueError,'原件指纹'): generate_stage4_plots(folder)
                (stage3/'best_joint_input_circuit.net').write_text('changed',encoding='utf8')
                with self.assertRaisesRegex(ValueError,'网表已变化'): generate_stage4_plots(folder)
                self.assertEqual(response.call_count,1)

    def test_power_axes_and_curves_equal_saved_hb_samples(self):
        sweep=sweep_fixture();figures=[]
        with patch('matplotlib.figure.Figure.savefig',autospec=True,side_effect=lambda fig,*a,**k:figures.append(fig)):
            plot_stage4_power_sweep(sweep,'unused.png')
        for ax,x,y in zip(figures[0].axes,('pout','pout','pin','pout'),('gain','pae','pout','pdc')):
            for line,run in zip(ax.lines,sweep['runs']):
                self.assertEqual(list(line.get_xdata()),run[x])
                self.assertEqual(list(line.get_ydata()),run[y])
        self.assertEqual(len(figures[0].legends),1)
        plt.close(figures[0])

    def test_power_sweep_rejects_missing_samples_and_wrong_power_reference(self):
        sweep=sweep_fixture();sweep['runs'][0]['gain'][0]+=1
        with self.assertRaisesRegex(ValueError,'原始功率参考'):plot_stage4_power_sweep(sweep,None)
        sweep=sweep_fixture();sweep['runs'][0]['pdc'].pop()
        with self.assertRaisesRegex(ValueError,'长度'):plot_stage4_power_sweep(sweep,None)


if __name__=='__main__': unittest.main()
