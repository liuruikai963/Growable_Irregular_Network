from pathlib import Path
import json, math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False})
out=Path('paper_draft/zh/figures');out.mkdir(parents=True,exist_ok=True)
def gamma(z):return (z-50)/(z+50)
def smith(ax):
 ax.add_patch(Circle((0,0),1,fill=False,lw=1,color='#566777'))
 for r in [.1,.2,.5,1,2,5]:
  x=np.linspace(-80,80,1400);g=(r+1j*x-1)/(r+1j*x+1);ax.plot(g.real,g.imag,color='#dbe2ea',lw=.45,zorder=0)
 for x in [-5,-2,-1,-.5,-.2,.2,.5,1,2,5]:
  r=np.linspace(0,80,1500);g=(r+1j*x-1)/(r+1j*x+1);ax.plot(g.real,g.imag,color='#dbe2ea',lw=.45,zorder=0)
 ax.axhline(0,color='#ccd7df',lw=.6);ax.set_aspect('equal');ax.set(xlim=(-1.02,1.02),ylim=(-1.02,1.02));ax.axis('off')
d=json.loads(Path('My_Optimizer/work/v41/output_pull_6ohm/load_target_expanded.json').read_text(encoding='utf8'))
fig,ax=plt.subplots(figsize=(6,5.4),layout='constrained');smith(ax)
zoom=ax.inset_axes([.54,.52,.40,.35]); zoom.set_facecolor('white')
colors=['#1976a9','#df762e','#18977a','#bd4f83','#ae921c']
for c,entry in zip(colors,d['trajectory']):
 z=np.array([complex(q['r'],q['x']) for q in entry['region'] if q.get('success',True)])
 g=(z-50)/(z+50);ax.scatter(g.real,g.imag,s=6,c=c,alpha=.45,label=f"{entry['freq_ghz']:.2f} GHz",rasterized=True);zoom.scatter(g.real,g.imag,s=5,c=c,alpha=.40,rasterized=True)
zoom.set(xlim=(-.62,-.25),ylim=(-.04,.22));zoom.grid(alpha=.15);zoom.tick_params(labelsize=6);zoom.set_title('目标样本局部放大',fontsize=7)
ax.legend(loc='lower right',fontsize=8,frameon=False);ax.set_title('负载目标样本：封装漏端',fontsize=11)
fig.savefig(out/'Fig_V41_Target.png',dpi=250);plt.close(fig)
fig,ax=plt.subplots(figsize=(6,4.8),layout='constrained');smith(ax)
p=(-.08,-.18);t=(-.52,.30)
ax.add_patch(Circle(t,.14,facecolor='#e4ad51',edgecolor='#c58a28',alpha=.22,zorder=1)); ax.plot(*p,'o',ms=7,color='#18354d',zorder=6);ax.annotate('当前点',p,xytext=(13,-16),textcoords='offset points',fontsize=10)
ax.annotate('目标区域',t,xytext=(-20,25),textcoords='offset points',fontsize=10,color='#8e5a12')
ax.add_patch(FancyArrowPatch(p,t,arrowstyle='->',mutation_scale=13,lw=1.3,color='#bc8c32',linestyle=':',zorder=3))
for dest,rad,color,ls in [((-.43,.21),-.22,'#177c71','-'),((-.33,.36),.20,'#2773a3','-'),((.34,-.30),.22,'#b85757','--'),((.18,-.57),-.25,'#b85757','--')]:
 ax.add_patch(FancyArrowPatch(p,dest,connectionstyle=f'arc3,rad={rad}',arrowstyle='-|>',mutation_scale=12,lw=1.8,color=color,linestyle=ls,zorder=4));ax.plot(*dest,'o',ms=4.5,color=color,zorder=5)
ax.text(-.94,-.88,'实线：保留候选    虚线：满足背离条件时跳过',fontsize=9,color='#33475b')
ax.set_title('候选方向筛选示意（单频）',fontsize=11)
fig.savefig(out/'Fig_V41_Smith_Direction.png',dpi=260);plt.close(fig)
print('figures created')
