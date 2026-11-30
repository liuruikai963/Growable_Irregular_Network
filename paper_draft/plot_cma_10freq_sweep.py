from pathlib import Path
import json, numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=Path('My_Optimizer/work/v41/cma_power_sweep_10freq/results.json');d=json.loads(p.read_text(encoding='utf8'))
fig,axs=plt.subplots(2,2,figsize=(7.4,5.8),layout='constrained')
assert len(d['results'])==10 and all(len(r['pin_dbm'])==19 for r in d['results'])
for r in d['results']:
 pin=np.array(r['pin_dbm']);pout=np.array(r['pout_dbm']); gain=np.array(r['gain_db']);pae=np.array(r['pae_percent']);pdc=np.array(r['pdc_w'])
 assert all(np.isfinite(x).all() for x in [pin,pout,gain,pae,pdc])
 for ax,x,y in zip(axs.flat,[pout,pout,pin,pout],[gain,pae,pout,pdc]):ax.plot(x,y,linewidth=1.5,marker='o',markersize=2.6,label=f"{r['frequency_ghz']:.2f} GHz")
for ax,x,y,title in zip(axs.flat,[r'$P_{out}$ (dBm)',r'$P_{out}$ (dBm)',r'$P_{in,avail}$ (dBm)',r'$P_{out}$ (dBm)'],['Gain (dB)','PAE (%)',r'$P_{out}$ (dBm)',r'$P_{dc}$ (W)'],['(a) Gain vs. output power','(b) PAE vs. output power','(c) Output vs. input power','(d) DC vs. output power']):
 ax.set(xlabel=x,ylabel=y,title=title);ax.grid(alpha=.22);ax.tick_params(labelsize=8)
handles,labels=axs[0,0].get_legend_handles_labels();fig.legend(handles,labels,loc='outside upper center',ncol=5,fontsize=8)
fig.savefig('paper_draft/zh/figures/Fig_V41_CMA_PowerSweep_10freq.png',dpi=260);plt.close(fig)
print('Ten frequencies, 190 samples; PAE uses net accepted RF power; DC uses gate plus drain.')
