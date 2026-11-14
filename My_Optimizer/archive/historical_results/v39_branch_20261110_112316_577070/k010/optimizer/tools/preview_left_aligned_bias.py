"""偏置左对齐方案的独立几何预览；不会修改正式网表或运行求解器。"""
import copy
import hashlib
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from shapely.affinity import translate
from shapely.geometry import box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'core'))
import config
from board_geometry import apply_board_fillets, draw_copper_polygons, network_layout, validate_port_contacts
from network_contract import junctions


def make_board(text, rounded, branch_patches=False):
    net = network_layout(text, 'out', lumped_pads=False)
    # 保持主干不动，将完整偏置支路平移到其左边缘；P1、P3 跟随新的实体边界。
    dx = net['segments']['TL_main'].bounds[0] - net['segments']['TL_bias'].bounds[0]
    for cid in ('TL_bias', 'TL_bias_lp_3'):
        net['segments'][cid] = translate(net['segments'][cid], xoff=dx)
    net['ports'] = copy.deepcopy(net['ports'])
    for port in net['ports']:
        if port['net'] in ('N_P1', 'N_P3'):
            port['x'] += dx
    metal = list(net['segments'].values())
    if branch_patches:
        for j in junctions(net['graph']):
            if not any(k in j['branch'].lower() for k in ('sis_root', 'stub', 'trap')):
                continue
            x, y = net['coords'][j['net']]
            width, root = max(j['widths'][:2]), j['widths'][2]
            metal.append(box(x-root/2, y-width/2, x+root/2, y+width/2))
    copper = unary_union(metal)
    net['polygons'] = list(copper.geoms) if copper.geom_type == 'MultiPolygon' else [copper]
    board = dict(networks=[net], polygons=net['polygons'], bounds=copper.bounds)
    previous = config.CORNER_STYLE
    try:
        config.CORNER_STYLE = 'filleted' if rounded else 'rectangular'
        board = apply_board_fillets(board)
    finally:
        config.CORNER_STYLE = previous
    validate_port_contacts(net)
    return board, dx


def main():
    source = ROOT/'results/03_joint_evaluation/best_joint_output_circuit.net'
    text = source.read_text(encoding='utf8')
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False
    fig, axes = plt.subplots(1, 2, figsize=(13, 7.2), constrained_layout=True)
    for ax, patched in zip(axes, (False, True)):
        board, dx = make_board(text, True, branch_patches=patched)
        draw_copper_polygons(ax, board['polygons'], facecolor='#d99a46', edgecolor='#815520', linewidth=1.2)
        for port, label in zip(board['networks'][0]['ports'], ('P1 · Drain', 'P2 · RF', 'P3 · VDD')):
            x, y, w = port['x'], port['y'], port['width']
            ax.plot([x, x] if port['axis']=='X' else [x-w/2,x+w/2],
                    [y-w/2,y+w/2] if port['axis']=='X' else [y,y], color='#295b84', lw=2)
            offset = (-1.7,-1.4) if label.startswith('P1') else ((.4,-1.1) if label.startswith('P2') else (.5,.7))
            ax.annotate(label, (x,y), xytext=(x+offset[0],y+offset[1]), color='#295b84',fontsize=10)
        ax.set_title(('支路补铜' if patched else '支路不补铜')+' · 有圆角', fontsize=13)
        ax.set_aspect('equal'); ax.set_xlim(-4.5,20.8); ax.set_ylim(-8,18.3); ax.axis('off')
    fig.suptitle('输出网络预览：偏置线左边缘与主干左边缘对齐', fontsize=15)
    fig.text(.5,.01,f'几何预览：偏置及 P1/P3 参考面平移 {dx:.3f} mm；尚未验证与 ADS 的电气等效',
             ha='center',fontsize=10,color='#4a5665')
    folder=ROOT/'results/output_junction_ablation_preview'
    folder.mkdir(parents=True,exist_ok=True)
    out=folder/'left_aligned_branch_comparison.png'
    fig.savefig(out,dpi=200,bbox_inches='tight',metadata={'SourceSHA256':hashlib.sha256(source.read_bytes()).hexdigest()})
    plt.close(fig)
    print(f'输出 {out}；偏移 {dx:.6f} mm；三个端口均通过几何接触检查')


if __name__ == '__main__':
    main()
