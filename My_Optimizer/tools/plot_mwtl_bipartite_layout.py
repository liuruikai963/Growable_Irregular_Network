"""Render bipartite networks from the netlist used by the ADS layout preview."""
import hashlib
import json
import math
import re
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from shapely.geometry import LineString, Point

root = Path(__file__).resolve().parents[2]
netlist = root / 'work/hfss_ads_dxf/liu_final_legacy_evidence/netlist.log'
placement = json.loads((root / 'My_Optimizer/tools/ads_layout_liu_final_placement.json').read_text(encoding='utf8'))
if hashlib.sha256(netlist.read_bytes()).hexdigest() != placement['netlist_sha256']:
    raise ValueError('Netlist does not match the layout placement')
source = netlist.read_text(encoding='utf8')
components = {}
for match in re.finditer(r'^(MLIN2?|MTEE_ADS|R|C):(\w+)\s+([^\n]+)', source, re.M):
    kind, name, rest = match.groups()
    count = 3 if kind == 'MTEE_ADS' else 2
    nodes = rest.split()[:count]
    components[name] = (kind, nodes)

ports = {'input': {'RF in': 'N__18', 'Gate': 'N__8', 'VGS': 'N__2'},
         'output': {'Drain': 'N__46', 'RF out': 'N__49', 'VDD': 'N__47'}}
layout = root / 'My_Optimizer/work/mwtl_figure_preview/liu_final_0402_body_nominal.png'
output = root / 'My_Optimizer/work/mwtl_figure_preview/liu_bipartite_and_layout.png'
fig = plt.figure(figsize=(12, 9), layout='constrained')
grid = fig.add_gridspec(2, 2, height_ratios=[1.2, 1])
for col, role in enumerate(('input', 'output')):
    ax = fig.add_subplot(grid[0, col])
    names = placement['groups'][role] + [item['name'] for item in placement['bodies'][role]]
    graph = {}
    edges = []
    for name in names:
        if name not in components:
            raise ValueError(f'Missing netlist component: {name}')
        kind, nets = components[name]
        graph['c:' + name] = (kind, name)
        for net in nets:
            graph['n:' + net] = ('net', 'GND' if net == '0' else net.replace('N__', 'N'))
            edges.append(('c:' + name, 'n:' + net))
    for label, net in ports[role].items():
        if 'n:' + net not in graph:
            raise ValueError(f'Port net absent: {label} {net}')
        graph['p:' + label] = ('port', label)
        edges.append(('p:' + label, 'n:' + net))
    seen = {next(iter(graph))}
    while True:
        grown = seen | {b for a, b in edges if a in seen} | {a for a, b in edges if b in seen}
        if grown == seen:
            break
        seen = grown
    if len(seen) != len(graph) or any(not b.startswith('n:') or a.startswith('n:') for a, b in edges):
        raise ValueError(f'{role} graph is not connected and bipartite')
    pos = {}
    def chain(labels, coordinates):
        for label, xy in zip(labels.split(), coordinates):
            if label in pos and pos[label] != xy:
                raise ValueError(f'Conflicting coordinates: {label}')
            pos[label] = xy
    if role == 'input':
        main_nodes = ['p:RF in', 'n:N__18', 'c:TL13', 'n:N__24', 'c:C6', 'n:N__32', 'c:TL3', 'n:N__0', 'c:Tee2', 'n:N__13', 'c:TL1', 'n:N__6', 'c:Tee1', 'n:N__3']
        for i, node in enumerate(main_nodes):
            pos[node] = (i, 0 if i in (0, 8, 12, 13) else .32 * math.sin(i * math.pi / 4))
        chain('c:R1 c:C9 n:N__43 c:TL19 n:N__21 c:Tee6 n:N__39 c:TL15 n:N__8 p:Gate',
              [(14,.65),(14,-.65),(15,0),(16,.15),(17,.10),(18,0),(19,-.12),(20,-.1),(21,0),(22,0)])
        chain('n:N__11 c:TL2 n:N__12 c:Tee9 n:N__42 c:TL21 n:N__2 p:VGS', [(12,i) for i in range(1,9)])
        chain('n:N__31 c:TL14 n:N__16 c:C7 n:0', [(i,4) for i in range(11,6,-1)])
        chain('n:N__15 c:TL5 n:N__10', [(8,-1),(8,-2),(8,-3)])
        chain('n:N__14 c:TL20 n:N__7', [(18,-1),(18,-2),(18,-3)])
    else:
        main_nodes = ['p:Drain','n:N__46','c:TL17','n:N__40','c:Tee5','n:N__26','c:TL7','n:N__25','c:Tee3','n:N__27','c:TL8','n:N__28','c:Tee4','n:N__56','c:TL10','n:N__22','c:C10','n:N__48','c:TL18','n:N__49','p:RF out']
        for i, node in enumerate(main_nodes):
            pos[node] = (i, 0 if i in (0, 4, 8, 12, 20) else .32 * math.sin(i * math.pi / 4))
        chain('n:N__23 c:TL6 n:N__50 c:Tee8 n:N__37 c:TL22 n:N__47 p:VDD', [(8,i) for i in range(1,9)])
        chain('n:N__44 c:TL16 n:N__5 c:C8 n:0', [(i,4) for i in range(7,2,-1)])
        chain('n:N__36 c:TL12 n:N__35', [(4,-1),(4,-2),(4,-3)])
        chain('n:N__34 c:TL11 n:N__33', [(12,-1),(12,-2),(12,-3)])
    if set(pos) != set(graph):
        raise ValueError(f'Unpositioned or extra nodes: {set(graph) ^ set(pos)}')
    raw_pos = pos
    def bend(x, y):
        u = (x - 11) / 11
        return (.76 * (11 + (x - 11) * (1 - .12 * u * u) + .48 * math.sin(y * .65)),
                y - 4.0 * math.sin(math.pi * x / 22) + 1.5 * u**4)
    pos = {node: bend(x, y) for node, (x, y) in raw_pos.items()}
    lines = []
    for a, b in edges:
        x1, y1 = raw_pos[a]; x2, y2 = raw_pos[b]
        lines.append(LineString([bend(x1 + (x2-x1)*i/24, y1 + (y2-y1)*i/24) for i in range(25)]))
    for i, (a, b) in enumerate(edges):
        for j in range(i):
            if not ({a, b} & set(edges[j])) and lines[i].intersects(lines[j]):
                raise ValueError(f'Unconnected crossing: {a,b} and {edges[j]}')
        for n, xy in pos.items():
            if n not in (a, b) and lines[i].distance(Point(xy)) < .26:
                raise ValueError(f'Edge overlaps node: {a,b} and {n}')
    for line in lines:
        xs, ys = line.xy
        ax.plot(xs, ys, color='#718096', lw=.9, zorder=1)
    colors = {'net': '#b92046', 'MLIN2': '#253246', 'MTEE_ADS': '#684aa0',
              'C': '#d27821', 'R': '#d27821', 'port': '#258b57'}
    for node in graph:
        kind, label = graph[node]
        ax.add_patch(Circle(pos[node], .27, facecolor=colors[kind], edgecolor='white', lw=.5, zorder=2))
        ax.text(*pos[node], label.replace('RF ', 'RF\n'), ha='center', va='center', fontsize=4.1, color='white', zorder=3)
    ax.set_title('(a) Input network' if role == 'input' else '(b) Output network', fontsize=12)
    ax.set_aspect('equal'); ax.set_xlim(-.8, 17.5); ax.set_ylim(-7.8, 6)
    ax.axis('off')
image = mpimg.imread(layout)
for col, (left, right) in enumerate(((0, image.shape[1] // 2), (image.shape[1] // 2, image.shape[1]))):
    ax = fig.add_subplot(grid[1, col])
    ax.imshow(image[:, left:right])
    ax.set_title('(c) Input layout' if col == 0 else '(d) Output layout', fontsize=12)
    ax.axis('off')
fig.savefig(output, dpi=220)
plt.close(fig)
print(output)
