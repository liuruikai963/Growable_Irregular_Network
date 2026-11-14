"""对照输出网有/无三通矩形时的真实计算几何；不调用 ADS/HFSS。"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from shapely.geometry import box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core'))
from board_geometry import apply_board_fillets, draw_copper_polygons, network_layout
from network_contract import junctions
from test_output_junction_ablation import geometry


def main():
    path = ROOT / 'results/03_joint_evaluation/best_joint_output_circuit.net'
    net = network_layout(path.read_text(encoding='utf8'), 'out', lumped_pads=False)
    segments = list(net['segments'].values())
    tees = junctions(net['graph'])
    patches = []
    for j in tees:
        x, y = net['coords'][j['net']]
        w, root = max(j['widths'][:2]), j['widths'][2]
        patches.append(box(x-root/2, y-w/2, x+root/2, y+w/2))
    without = unary_union(segments)
    with_patch = unary_union(segments + patches)
    p = next(p for p in net['ports'] if p['net']=='N_P1')
    j = next(j for j in tees if j['branch']=='TL_sis_root_7')
    jx, jy = net['coords'][j['net']]
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.2), constrained_layout=True)
    for column, (title, copper) in enumerate((('保留接头矩形', with_patch), ('删除全部接头矩形', without))):
        for row in range(2):
            ax = axes[row, column]
            shapes = list(copper.geoms) if copper.geom_type == 'MultiPolygon' else [copper]
            draw_copper_polygons(ax, shapes, facecolor='#d99a46', edgecolor='#815520', linewidth=1.2)
            ax.set_aspect('equal'); ax.grid(color='#dce4e9', linewidth=.6); ax.set_xlabel('x (mm)'); ax.set_ylabel('y (mm)')
            if row == 0:
                ax.set_title(title + '：漏极 P1 与偏置接头')
                ax.set_xlim(-1.35, 2.65); ax.set_ylim(-2.4, 3.2)
                ax.plot([p['x'],p['x']],[-p['width']/2,p['width']/2], color='#d22750', linewidth=2.8)
                ax.annotate('P1 端口面', (p['x'],0), xytext=(-1.25,-2.1), color='#ac163a',
                            arrowprops=dict(arrowstyle='->',color='#ac163a'))
                ax.text(.25,-.55,'主干',color='#4d310d');ax.text(.12,2.4,'偏置线',color='#4d310d')
            else:
                ax.set_title(title + '：第一条谐波支路')
                ax.set_xlim(jx-1.45,jx+1.8);ax.set_ylim(-3.4,2.6)
                ax.axvline(jx,color='#8393a1',linewidth=.8,linestyle='--')
                ax.text(jx-.9,.4,'主干',color='#4d310d'); ax.text(jx+.35,-2.8,'支路',color='#4d310d')
                ax.text(jx-1.32,2.22,'虚线：三通中心',fontsize=9,color='#667887')
    fig.suptitle('输出网络接头：原始矩形几何对照（均未倒圆角）', fontsize=15)
    fig.legend(handles=[Line2D([0],[0],color='#d22750',lw=2.8,label='保持原位置的 P1 端口面')],
               loc='lower center', frameon=False)
    out=ROOT/'results/output_junction_ablation_preview'
    out.mkdir(parents=True,exist_ok=True)
    dest=out/'junction_contact_comparison.png'
    fig.savefig(dest,dpi=200,bbox_inches='tight');plt.close(fig)
    print(dest)

    text=path.read_text(encoding='utf8')
    baseline=network_layout(text,'out',lumped_pads=False)
    baseline=apply_board_fillets(dict(networks=[baseline],polygons=baseline['polygons'],
        bounds=baseline['polygons'][0].bounds,name='Reference_Output'))
    boards=[('参照组：有补铜、有圆角',baseline),
            ('实验组一：无补铜、有圆角',geometry(text,True)),
            ('实验组二：无补铜、无圆角',geometry(text,False))]
    fig, axes=plt.subplots(3,1,figsize=(11,16),constrained_layout=True)
    for ax,(title,board) in zip(axes,boards):
        n=board['networks'][0]
        draw_copper_polygons(ax,board['polygons'],facecolor='#d99a46',edgecolor='#815520',linewidth=1.2)
        for port,label in zip(n['ports'],['P1 · Drain','P2 · RF','P3 · VDD']):
            x,y,w=port['x'],port['y'],port['width']
            ax.plot([x,x] if port['axis']=='X' else [x-w/2,x+w/2],
                    [y-w/2,y+w/2] if port['axis']=='X' else [y,y],color='#295b84',lw=1.8)
            dx,dy=((-1.0,-1.0) if label.startswith('P1') else
                   ((.5,-.8) if label.startswith('P2') else (.3,.7)))
            ax.annotate(label,(x,y),xytext=(x+dx,y+dy),fontsize=10,color='#295b84')
        ax.set_title(title,fontsize=13,loc='left',pad=6)
        ax.set_aspect('equal');ax.set_xlim(-2.3,19.5);ax.set_ylim(-8,18.5);ax.axis('off')
    fig.suptitle('阶段三输出网络：完整铜箔版图对照',fontsize=16)
    dest=out/'full_output_layout_comparison.png'
    fig.savefig(dest,dpi=200,bbox_inches='tight');plt.close(fig)
    print(dest)


if __name__ == '__main__':
    main()
