from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False})
out=Path('paper_draft/zh/figures');out.mkdir(parents=True,exist_ok=True)
def smith(ax):
 ax.add_patch(Circle((0,0),1,fill=False,lw=1.3,color='#4c5e70'))
 for r in [.1,.2,.5,1,2,5]:
  x=np.linspace(-100,100,2000);g=(r+1j*x-1)/(r+1j*x+1);ax.plot(g.real,g.imag,c='#dce5ec',lw=.6)
 for x in [-5,-2,-1,-.5,-.2,.2,.5,1,2,5]:
  r=np.linspace(0,100,2000);g=(r+1j*x-1)/(r+1j*x+1);ax.plot(g.real,g.imag,c='#dce5ec',lw=.6)
 ax.axhline(0,c='#cbd6de',lw=.6);ax.set(xlim=(-1.05,1.05),ylim=(-1.05,1.05));ax.set_aspect('equal');ax.axis('off')
def g(z):return (z-1)/(z+1)
def render(name,title,gcurve,idx,labels,subtitle):
 fig,ax=plt.subplots(figsize=(5.6,5.1),layout='constrained');smith(ax)
 ax.plot(gcurve.real,gcurve.imag,color='#18827c',lw=2.5)
 for n,j in enumerate(idx):
  z=gcurve[j];ax.plot(z.real,z.imag,'o',ms=7,color=['#1a344c','#cc752d','#b3394a'][n],zorder=4)
  delta=[(10,-22),(12,12),(-62,14)][n];ax.annotate(labels[n],(z.real,z.imag),xytext=delta,textcoords='offset points',fontsize=9,color='#263a4c',bbox=dict(facecolor='white',edgecolor='none',alpha=.85,pad=1))
  if n>0:
   k=max(0,j-14);a=gcurve[k];ax.annotate('',xy=(z.real,z.imag),xytext=(a.real,a.imag),arrowprops=dict(arrowstyle='->',lw=1.8,color='#18827c'))
 ax.set_title(title,fontsize=11,pad=9);fig.text(.5,.005,subtitle,ha='center',fontsize=8,color='#42596b')
 fig.savefig(out/name,dpi=240,bbox_inches='tight');plt.close(fig)
# Fixed reference and ideal 50-ohm line: Gamma rotates clockwise with electrical length.
theta=np.linspace(0,.65,250);start=.4+.45j;curve=g(start)*np.exp(-2j*theta)
render('Fig_V41_Operator_Trunk.png','(a) 主干延长：传输线变换',curve,[0,120,249],['起点','候选 1','候选 2'],'示意：固定频率、50 Ω 无耗线，改变新增线电长度')
# An open shunt stub alters susceptance at fixed conductance; length 0 has zero admittance.
base=.85+.55j;th=np.linspace(0,.65,250);y=1/base+1j*np.tan(th);curve=g(1/y)
render('Fig_V41_Operator_Stub.png','(b) 开路支路接入：并联电纳',curve,[0,120,249],['未接入','候选 1','候选 2'],'示意：接入点归一化电导不变，改变开路支路长度')
# Ideal RF-short shunt bias line: theta starts at quarter wave, no added susceptance.
th=np.linspace(np.pi/2,1.02,250);y=1/base-1j/np.tan(th);curve=g(1/y)
render('Fig_V41_Operator_Bias.png','(c) 偏置线接入：馈电支路加载',curve,[0,120,249],['近似开路','候选 1','候选 2'],'示意：理想射频短路终接偏置线；实际去耦需 ADS 复核')
print('Three operator figures created')
