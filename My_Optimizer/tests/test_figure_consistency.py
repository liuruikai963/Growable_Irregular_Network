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
from stage4_plotter import generate_stage4_plots,plot_stage4_fixed_drive_response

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


class FigureConsistency(unittest.TestCase):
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
            snp=folder/'Filleted_Stepped_3Port.s3p';snp.write_text('saved S3P',encoding='utf8')
            geometry={'polygons':[],'holes':[],'ports':[]}
            for base in (attempt,folder): (base/'board_geometry.json').write_text(json.dumps(geometry),encoding='utf8')
            points=[dict(freq_ghz=f,pin_dbm=30,pae=60,pout=40,gain=10,pdc=15) for f in (2,3)]
            summary=dict(state='DONE',solver_valid=True,geometry_scope='output_only_3port',run_dir=str(attempt),results=points,freqs_ghz=[2,3],fingerprint=digest,sparameter_sha256=hashlib.sha256(snp.read_bytes()).hexdigest())
            (folder/'em_filleted_summary.json').write_text(json.dumps(summary),encoding='utf8')
            (attempt/'ads_points.json').write_text(json.dumps(points),encoding='utf8')
            (folder/'em_dynamic_curves.json').write_text('{"unverified": "old sweep"}',encoding='utf8')
            with patch('stage4_plotter.plot_stage4_fixed_drive_response') as response,patch('stage4_plotter.plot_filleted_em_layout'):
                generate_stage4_plots(folder)
                self.assertEqual(response.call_args.args[0]['results'],points)
                (stage3/'best_joint_input_circuit.net').write_text('changed',encoding='utf8')
                with self.assertRaisesRegex(ValueError,'网表已变化'): generate_stage4_plots(folder)
                self.assertEqual(response.call_count,1)

    def test_plotted_response_points_equal_saved_results(self):
        points=[dict(freq_ghz=f,pin_dbm=30,pae=pae,pout=pout,gain=pout-30,pdc=pdc) for f,pae,pout,pdc in ((2.6,62,41,22),(4,55,39,14))]
        summary=dict(results=points,freqs_ghz=[2.6,4])
        figures=[]
        with patch('matplotlib.figure.Figure.savefig',autospec=True,side_effect=lambda fig,*a,**k:figures.append(fig)):
            plot_stage4_fixed_drive_response(summary,'unused.png')
        for ax,key in zip(figures[0].axes,('gain','pae','pout','pdc')):
            self.assertEqual(list(ax.lines[0].get_xdata()),summary['freqs_ghz'])
            self.assertEqual(list(ax.lines[0].get_ydata()),[p[key] for p in points])


if __name__=='__main__': unittest.main()
