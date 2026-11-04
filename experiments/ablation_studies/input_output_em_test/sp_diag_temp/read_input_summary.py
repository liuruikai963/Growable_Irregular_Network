import json
from pathlib import Path
p = Path('My_Optimizer/results/02_input_network/input_summary.json')
data = json.loads(p.read_text(encoding='utf-8'))
print('Keys:', list(data.keys()))
print('Architecture:', data.get('topology', {}).get('architecture'))
print('Matching trunk count:', data.get('topology', {}).get('matching_trunk_count'))
if 'growth_dispatch' in data:
    gd = data['growth_dispatch']
    print('Policy:', gd.get('policy'))
    print('Stop reason:', gd.get('stop_reason'))
    print('Action count in trace:', len(gd.get('trace', [])))
    for i, t in enumerate(gd.get('trace', [])):
        act = t.get('action')
        el = t.get('eligible')
        sr = t.get('stop_reason')
        sec = t.get('next_trunk_sections')
        ev = t.get('evaluation')
        pae = ev.get('pae_mean') if ev else None
        print(f"  Step {i}: action={act}, next_sec={sec}, eligible={el}, pae_mean={pae}, stop_reason={sr}")
