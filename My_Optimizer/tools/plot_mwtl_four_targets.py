"""Plot recorded fundamental and second-harmonic pull samples on Smith charts."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

root = Path(__file__).resolve().parents[2]
files = [
    ('(a) Input fundamental', 'My_Optimizer/core/broadband_gate_z_trajectory.json'),
    ('(b) Input second harmonic', 'My_Optimizer/core/harmonic_sourcepull_trajectory.json'),
    ('(c) Output fundamental', 'My_Optimizer/load_pull/broadband_zopt_trajectory.json'),
    ('(d) Output second harmonic', 'My_Optimizer/core/harmonic_loadpull_trajectory.json'),
]
freqs = [2.6, 2.95, 3.3, 3.65, 4.0]
colors = ['#0072b2', '#d55e00', '#009e73', '#cc79a7', '#9a7900']
fig, axes = plt.subplots(2, 2, figsize=(9, 9), layout='constrained')
for ax, (title, path) in zip(axes.flat, files):
    data = json.loads((root / path).read_text(encoding='utf8'))
    trajectory = data['trajectory']
    if [round(row['freq_ghz'], 2) for row in trajectory] != freqs:
        raise ValueError(f'Unexpected frequency grid: {path}')
    t = np.linspace(0, 2*np.pi, 500)
    ax.plot(np.cos(t), np.sin(t), color='#4a596b', lw=.9)
    for r in [0.2, 0.5, 1, 2, 5]:
        x = np.tan(np.linspace(-np.pi/2 + .001, np.pi/2 - .001, 3000))
        z = r + 1j*x
        g = (z-1)/(z+1)
        ax.plot(g.real, g.imag, color='#d9dfe5', lw=.5)
    for x in [-5, -2, -1, -.5, -.2, .2, .5, 1, 2, 5]:
        r = np.r_[0, np.geomspace(.0001, 1000, 3000)]
        z = r + 1j*x
        g = (z-1)/(z+1)
        ax.plot(g.real, g.imag, color='#d9dfe5', lw=.5)
    ax.axhline(0, color='#c1c9d0', lw=.6)
    harmonic = 'second harmonic' in title
    for index, (row, color, f) in enumerate(zip(trajectory, colors, freqs)):
        samples = row['region']
        z = np.array([complex(p['r'], p['x']) if isinstance(p, dict) else complex(*p) for p in samples])
        if not len(z):
            raise ValueError(f'Empty target samples: {path}, {f}')
        gamma = (z-50)/(z+50)
        if harmonic:
            # Concentric rings distinguish frequencies sharing one sampled impedance.
            ax.scatter(gamma.real, gamma.imag, s=110-index*18, facecolors='none',
                       edgecolors=color, linewidths=1, zorder=3+index)
            best = complex(*row['second_harmonic_z_opt'])
            gbest = (best-50)/(best+50)
            ax.scatter(gbest.real, gbest.imag, marker='*', s=55, color=color,
                       edgecolors='black', linewidths=.4, zorder=10+index)
        else:
            ax.scatter(gamma.real, gamma.imag, s=8, alpha=.65, color=color)
    ax.set(title=title, aspect='equal', xlim=(-1.05,1.05), ylim=(-1.05,1.05))
    ax.axis('off')
handles = [Line2D([], [], marker='o', linestyle='', markerfacecolor='none',
                  markeredgecolor=c, label=f'{f:g} GHz') for f, c in zip(freqs, colors)]
handles.append(Line2D([], [], marker='*', linestyle='', markerfacecolor='#777',
                      markeredgecolor='black', label='Best 2f sample'))
fig.legend(handles=handles, loc='outside lower center', ncol=3, fontsize=9)
out = root / 'My_Optimizer/work/mwtl_figure_preview/four_target_smith.png'
out.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out, dpi=220)
plt.close(fig)
print(out)
