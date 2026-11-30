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
  x=np.linspace(-100,100,2000);g=(r+1j*x-1)/(r+1j*x+1);ax.plot(g.real,g.imag,c='#a6b9c9',lw=.85)
 for x in [-5,-2,-1,-.5,-.2,.2,.5,1,2,5]:
  r=np.linspace(0,100,2000);g=(r+1j*x-1)/(r+1j*x+1);ax.plot(g.real,g.imag,c='#a6b9c9',lw=.85)
 ax.axhline(0,c='#91a8ba',lw=.9);ax.set(xlim=(-1.05,1.05),ylim=(-1.05,1.05));ax.set_aspect('equal');ax.axis('off')
def g(z):return (z-1)/(z+1)
def render(name,title,gcurve,idx,labels,subtitle):
 fig,ax=plt.subplots(figsize=(4.8,2.7),layout='constrained');smith(ax)
 xs,ys=gcurve.real,gcurve.imag
 cx=(xs.min()+xs.max())/2;cy=(ys.min()+ys.max())/2
 width=max((xs.max()-xs.min())*2.0,(ys.max()-ys.min())*3.4,.48)
 height=width*.55
 ax.set(xlim=(cx-width/2,cx+width/2),ylim=(cy-height/2,cy+height/2));ax.set_aspect('equal')
 ax.plot(xs,ys,color='#18827c',lw=2.7,zorder=3)
 for n,j in enumerate([0,len(gcurve)-1]):
  z=gcurve[j];ax.plot(z.real,z.imag,'o',ms=6,color=['#1a344c','#b3394a'][n],zorder=4)
  delta=[(7,-13),(7,7)][n];ax.annotate(['起点','终点'][n],(z.real,z.imag),xytext=delta,textcoords='offset points',fontsize=9,color='#263a4c',bbox=dict(facecolor='white',edgecolor='none',alpha=.8,pad=.8),zorder=5)
 z=gcurve[-1];a=gcurve[-16];ax.annotate('',xy=(z.real,z.imag),xytext=(a.real,a.imag),arrowprops=dict(arrowstyle='->',lw=2.0,color='#18827c'))
 ax.set_title(title,fontsize=10,pad=4)
 fig.savefig(out/name,dpi=260,bbox_inches='tight');plt.close(fig)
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
