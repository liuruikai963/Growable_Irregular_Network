from pathlib import Path
import sys,math,json,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle,Rectangle,FancyArrowPatch
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
from board_geometry import network_layout,draw_copper_polygons
base=root/'My_Optimizer/work/v41/compare/20261123_001643_b98fe909/B/03_joint_evaluation'
sources={'in':base/'best_joint_input_circuit.net','out':base/'best_joint_output_circuit.net'}
layouts={k:network_layout(p.read_text(encoding='utf8'),k,check=False) for k,p in sources.items()}
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False})
fig,axes=plt.subplots(2,2,figsize=(12.5,10),layout='constrained',gridspec_kw={'height_ratios':[1.15,1.0]})
for col,role in enumerate(('in','out')):
 d=layouts[role]; graph=d['graph'];coords=dict(d['coords'])
 if '0' in graph.nets:
  pads=d['ground_pads']; coords['0']=(pads[0]['x']+1.4,pads[0]['y']+.9) if pads else (0,0)
 missing=set(graph.nets)-set(coords)
 if missing:raise ValueError(f'{role} missing geometry nets {missing}')
 ax=axes[0,col]; compcoords={}
 for cid,c in graph.components.items():
  ns=graph.comp_to_nets[cid]
  if len(ns)==1:
   n=ns[0];x,y=coords[n]
   offset=(-1.0,0) if cid in ('P_Source','P_Drain') else ((1.1,0) if cid in ('P_Gate','P_RF_Out') else (0,1.1))
   cp=(x+offset[0],y+offset[1])
  else:
   a=np.array(coords[ns[0]],float);b=np.array(coords[ns[1]],float); cp=tuple((a+b)/2)
   if cid=='C_Stab':cp=(cp[0],cp[1]+.55)
   if cid=='R_Stab':cp=(cp[0],cp[1]-.55)
  compcoords[cid]=cp
  for i,n in enumerate(ns):
   a,b=coords[n],cp
   ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-',connectionstyle=f'arc3,rad={0.18 if i%2==0 else -0.18}',color='#8ca0ae',linewidth=1.15,zorder=1))
  fc={'TL':'#315775','C':'#db9250','R':'#bc7140','Port':'#3e8c6d'}[c.comp_type]
  ax.scatter([cp[0]],[cp[1]],s=25 if c.comp_type=='TL' else 32,marker='s',facecolor=fc,edgecolor='white',linewidth=.45,zorder=4)
  if c.comp_type == 'Port':
   label=cid.replace('P_Source','IN').replace('P_Gate','G').replace('P_VGS','VGS').replace('P_Drain','D').replace('P_RF_Out','OUT').replace('P_VDD','VDD').replace('C_Block_In','Cblk').replace('C_Bypass_Gate','Cbyp').replace('C_Block','Cblk').replace('C_Bypass','Cbyp').replace('R_Stab','Rstab').replace('C_Stab','Cstab')
   ax.annotate(label,cp,xytext=(3,3),textcoords='offset points',fontsize=6,color='#31475a')
 for net,xy in coords.items():
  if net in graph.nets:ax.scatter([xy[0]],[xy[1]],s=17,c='#c15e66',edgecolors='white',linewidths=.35,zorder=3)
 for cid,ns in graph.comp_to_nets.items():
  assert cid in compcoords and all(n in coords for n in ns)
 ax.set_aspect('equal',adjustable='datalim');ax.margins(.13);ax.axis('off');ax.set_title('(a) 输入网络二部图' if role=='in' else '(b) 输出网络二部图',fontsize=11,fontweight='bold')
 ax=axes[1,col];draw_copper_polygons(ax,d['polygons'],facecolor='#d89a47',edgecolor='#805827',lw=.9)
 for pp in d['ground_pads']:
  ax.add_patch(Rectangle((pp['x']-pp['width']/2,pp['y']-pp['length']/2),pp['width'],pp['length'],facecolor='#d89a47',edgecolor='#805827',lw=.7))
 # Draw external lumped connections only; gaps remain nonconductive.
 for x in d['lumped']:
  ns=x['nodes']
  if '0' in ns:continue
  a,b=(d['coords'][n] for n in ns)
  ax.plot([a[0],b[0]],[a[1],b[1]],color='#26719c',linestyle='--',lw=1.0)
 ax.autoscale_view();ax.set_aspect('equal',adjustable='datalim');ax.margins(.15);ax.axis('off');ax.set_title('(c) 输入网络铜箔预览' if role=='in' else '(d) 输出网络铜箔预览',fontsize=11,fontweight='bold')
fig.legend(handles=[Line2D([0],[0],marker='o',color='w',markerfacecolor='#c15e66',markersize=7,label='连接节点'),Line2D([0],[0],marker='s',color='w',markerfacecolor='#315775',markersize=7,label='微带元件'),Line2D([0],[0],marker='s',color='w',markerfacecolor='#db9250',markersize=7,label='集总器件'),Line2D([0],[0],marker='s',color='w',markerfacecolor='#3e8c6d',markersize=7,label='端口'),Line2D([0],[0],color='#26719c',ls='--',label='器件跨接示意')],loc='outside lower center',ncol=5,frameon=False,fontsize=9)
output=root/'paper_draft/zh/figures/Fig_V41_Graph_Layout.png'
fig.savefig(output,dpi=240,facecolor='white',metadata={'Sources':json.dumps({k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in sources.items()})});plt.close(fig)
print(output)
for role,d in layouts.items(): print(role,len(d['graph'].components),'components',len(d['graph'].nets),'nets',sum(len(ns) for ns in d['graph'].comp_to_nets.values()),'incidences',len(d['polygons']),'copper polygons')
