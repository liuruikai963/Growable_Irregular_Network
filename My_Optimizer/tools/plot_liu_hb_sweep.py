"""Plot an existing liu_working HB dataset without running a simulation."""
import math
import re
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[2]
dataset = root / 'work/liu_working/data/liu_em_yanzheng.ds'
output = root / 'My_Optimizer/work/mwtl_figure_preview/liu_hb_8freq.png'
dump = subprocess.run([r'D:\study\scientific research\ADS\ADS2020\bin\dsdump.exe', str(dataset)],
                      capture_output=True, text=True, check=True).stdout
header = dump.split('* Dependent number of variables:', 1)[1].split('----------', 1)[0]
names = re.findall(r'^\s*\d+: "([^"]+)" 0 [rci]', header, re.M)
required = ['V_rf_in', 'V_rf_out', 'V_dc_out', 'V_dc_in',
            'I_rf_in.i', 'I_rf_out.i', 'I_dc_out.i', 'I_dc_in.i']
indices = {name: names.index(name) for name in required}
curves = {}
for leaf in re.split(r'\* Leaf node name:', dump)[1:]:
    freq = re.search(r'Ivalue \d+: "RFfreq" = ([^\s]+)', leaf)
    pin = re.search(r'Ivalue \d+: "Pin" = ([^\s]+)', leaf)
    if not freq or not pin:
        continue
    points = {}
    for match in re.finditer(r'^([01]): [^\n]*\n((?:[^\n]*\n){%d})' % len(names), leaf, re.M):
        values = match.group(2).splitlines()
        def cv(value):
            value = value.strip()
            if value.startswith('('):
                a, b = value.strip('()').split(',')
                return complex(float(a), float(b))
            return complex(float(value), 0)
        points[int(match.group(1))] = {name: cv(values[i]) for name, i in indices.items()}
    if set(points) != {0, 1}:
        raise ValueError(f'Invalid HB data: {freq.group(1)} GHz, {pin.group(1)} dBm')
    dc, rf = points[0], points[1]
    pin_w = 0.5 * (rf['V_rf_in'] * rf['I_rf_in.i'].conjugate()).real
    pout_w = 0.5 * (rf['V_rf_out'] * rf['I_rf_out.i'].conjugate()).real
    pdc = (dc['V_dc_out'] * dc['I_dc_out.i'].conjugate()).real + (dc['V_dc_in'] * dc['I_dc_in.i'].conjugate()).real
    if not all(math.isfinite(x) and x > 0 for x in (pin_w, pout_w, pdc)):
        raise ValueError(f'Invalid power: {freq.group(1)} GHz, {pin.group(1)} dBm')
    pin_dbm = float(pin.group(1))
    pout = 10 * math.log10(1000 * pout_w)
    curves.setdefault(float(freq.group(1)), []).append((pin_dbm, pout, pout - pin_dbm, 100 * (pout_w - pin_w) / pdc, pdc))
if len(curves) != 8 or any(len(rows) != 19 for rows in curves.values()):
    raise ValueError('Expected eight frequencies and 19 power points each')
fig, axes = plt.subplots(2, 2, figsize=(8, 6), layout='constrained')
for f, rows in sorted(curves.items()):
    rows.sort()
    pin, pout, gain, pae, pdc = zip(*rows)
    for ax, x, y in zip(axes.flat, (pout, pout, pin, pout), (gain, pae, pout, pdc)):
        ax.plot(x, y, marker='.', markersize=3, linewidth=1.1, label=f'{f:.1f} GHz')
for ax, title, xlabel, ylabel in zip(axes.flat,
        ('(a) Gain vs. $P_{out}$', '(b) PAE vs. $P_{out}$', '(c) $P_{out}$ vs. $P_{in}$', '(d) $P_{dc}$ vs. $P_{out}$'),
        ('$P_{out}$ (dBm)', '$P_{out}$ (dBm)', '$P_{in}$ (dBm)', '$P_{out}$ (dBm)'),
        ('Gain (dB)', 'PAE (%)', '$P_{out}$ (dBm)', '$P_{dc}$ (W)')):
    ax.set(title=title, xlabel=xlabel, ylabel=ylabel)
    ax.grid(alpha=.25)
handles, labels = axes.flat[0].get_legend_handles_labels()
fig.legend(handles, labels, loc='outside upper center', ncol=4, fontsize=8)
output.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(output, dpi=220)
plt.close(fig)
print(f'{output}: {len(curves)} frequencies, {sum(map(len, curves.values()))} points')
