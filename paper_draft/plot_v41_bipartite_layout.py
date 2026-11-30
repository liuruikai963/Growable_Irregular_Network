from pathlib import Path
import sys,math,json,hashlib,re,collections,xml.etree.ElementTree as ET
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.patches import Circle,Rectangle,FancyArrowPatch
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
from board_geometry import network_layout,draw_copper_polygons
base=root/'My_Optimizer/work/v41/compare/20261123_001643_b98fe909/B/03_joint_evaluation'
sources={'in':base/'best_joint_input_circuit.net','out':base/'best_joint_output_circuit.net'}
layouts={k:network_layout(p.read_text(encoding='utf8'),k,check=False) for k,p in sources.items()}
mesh_path=root/'work/ads_workspace/simulation/MyLibrary_lib/banben41/layout/emSetup_MoM/proj.msh'
mesh_text=mesh_path.read_text(encoding='utf8')
points={int(i):(float(x)*1000,float(y)*1000) for i,x,y in re.findall(r'^\s*p\s+(\d+):\s*([\d.eE+\-]+)\s+([\d.eE+\-]+)\s+[\d.eE+\-]+',mesh_text,re.M)}
edges={int(i):(int(a),int(b)) for i,a,b in re.findall(r'^\s*s\s+(\d+):\s*(\d+)\s+(\d+)',mesh_text,re.M)}
cells=[]
edge_use=collections.Counter()
for _,raw in re.findall(r'^\s*c\s+(\d+):\s*([\d\s\-]+)[,;]',mesh_text,re.M):
 ids=[abs(int(v)) for v in raw.split()]; edge_use.update(ids); pairs=[edges[v] for v in ids]; order=[pairs[0][0],pairs[0][1]]; remaining=pairs[1:]
 while remaining:
  for i,(a,b) in enumerate(remaining):
   if a==order[-1] or b==order[-1]:
    order.append(b if a==order[-1] else a);remaining.pop(i);break
  else: raise ValueError('mesh cell has disconnected edges')
 if order[-1]!=order[0]: raise ValueError('mesh cell not closed')
 cells.append([points[i] for i in order[:-1]])
assert len(points)==2163 and len(edges)==4081 and len(cells)==1923
pinroot=ET.parse(mesh_path.with_name('proj.pin')).getroot()
pins={p.findtext('name'):(float(p.find('.//point/x').text)*1000,float(p.find('.//point/y').text)*1000) for p in pinroot.findall('pin')}

def lumped(ax, a, b, label, yoff=0):
 x1,y1=pins[a];x2,y2=pins[b]; mid=(x1+x2)/2; cy=(y1+y2)/2+yoff
 ax.plot([x1,x1,mid-.31],[y1,cy,cy],color='#263849',lw=1.0,zorder=7)
 ax.plot([mid+.31,x2,x2],[cy,cy,y2],color='#263849',lw=1.0,zorder=7)
 ax.add_patch(Rectangle((mid-.31,cy-.18),.62,.36,facecolor='white',edgecolor='#263849',lw=.9,zorder=8))
 ax.annotate(label,(mid,cy),xytext=(0,4 if yoff>=0 else -7),textcoords='offset points',ha='center',va='center',fontsize=5.5,color='#263849',zorder=9)

def bypass(ax,pin,label):
 x,y=pins[pin]; cy=y; mid=x+.75
 ax.plot([x,mid-.25],[y,cy],color='#263849',lw=1,zorder=7)
 ax.add_patch(Rectangle((mid-.25,cy-.18),.5,.36,facecolor='white',edgecolor='#263849',lw=.9,zorder=8))
 ax.plot([mid+.25,mid+.55],[cy,cy],color='#263849',lw=1,zorder=7)
 ax.plot([mid+.55,mid+.55],[cy-.22,cy+.22],color='#263849',lw=1,zorder=7)
 ax.annotate(label+' / GND',(mid,cy),xytext=(2,7),textcoords='offset points',ha='left',fontsize=5.5,color='#263849',zorder=9)


plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False})
fig,axes=plt.subplots(2,2,figsize=(12.5,10),layout='constrained',gridspec_kw={'height_ratios':[1.15,1.0]})
positions={
 'in': {'N_P1':(0,0),'net_net_net_P_Source':(.85,-.25),'net_net_net_src_rf':(1.9,-.55),'net_net_gate_step_15':(3,-.8),'J3_P1':(4.2,-.7),'net_net_N_sis_open_14':(4.25,-2),'net_net_net_tee11':(5.55,-.28),'net_net_net_rc_device':(6.8,-.65),'J1_P1':(8,-.55),'N_P2':(9.1,-.1),'net_net_N_sis_open_11':(8,-1.85),'net_net_N_sis_open_12':(8,1.05),'J2_P1':(5.45,1.55),'N_P3':(6.15,2.65),'net_net_N_bypass_interface_9':(4.35,2.45),'0':(3.35,2.65)},
 'out': {'N_P1':(0,-.1),'J0_P1':(1.35,-.65),'net_net_N_sis_open_10':(1.8,-2),'J2_P1':(3.25,-.85),'net_net_N_main_rf':(5.25,-.6),'net_net_N_rf_out':(6.8,-.35),'N_P2':(8.2,.05),'J1_P1':(3.6,1.15),'N_P3':(4.5,2.45),'net_net_N_bypass_interface_8':(2.4,2.2),'0':(1.3,2.45)}}
label_map={}
for col,role in enumerate(('in','out')):
 d=layouts[role]; graph=d['graph'];coords=positions[role]
 assert set(coords)==set(graph.nets), (role,set(graph.nets)-set(coords),set(coords)-set(graph.nets))
 ax=axes[0,col]; compcoords={}; netlabels={n:('GND' if n=='0' else f'N{i}') for i,n in enumerate(n for n in sorted(graph.nets) if n!='0')};netlabels['0']='GND'
 tl=0;component_labels={}
 for cid,c in graph.components.items():
  ns=graph.comp_to_nets[cid]
  if len(ns)==1:
   x,y=coords[ns[0]]; dx,dy=((-0.5,.1) if cid in ('P_Source','P_Drain') else ((.5,.1) if cid in ('P_Gate','P_RF_Out') else (.25,.35)))
   cp=(x+dx,y+dy)
  else:
   aa=np.array(coords[ns[0]],float);bb=np.array(coords[ns[1]],float);cp=tuple((aa+bb)/2)
   if cid=='C_Stab': cp=(cp[0],cp[1]+.27)
   if cid=='R_Stab': cp=(cp[0],cp[1]-.27)
  compcoords[cid]=cp
  for i,n in enumerate(ns):
   ax.add_patch(FancyArrowPatch(coords[n],cp,arrowstyle='-',connectionstyle=f'arc3,rad={0.10 if i%2==0 else -0.10}',color='#777777',linewidth=.9,zorder=1))
  if c.comp_type=='TL':
   tl+=1;label=f'TL{tl}';color='#202020'
  elif c.comp_type=='Port':
   label={'P_Source':'IN','P_Gate':'G','P_VGS':'VGS','P_Drain':'D','P_RF_Out':'OUT','P_VDD':'VDD'}[cid];color='#16853d'
  else:
   label={'R_Stab':'R','C_Stab':'C','C_Block_In':'C','C_Block':'C','C_Bypass':'C','C_Bypass_Gate':'C'}[cid];color='#c87d24'
  component_labels[cid]=label
  ax.scatter([cp[0]],[cp[1]],s=175,marker='o',facecolor=color,edgecolor='white',linewidth=.5,zorder=4)
  ax.text(*cp,label,color='white',ha='center',va='center',fontsize=5.3,zorder=5)
 for net,xy in coords.items():
  ax.scatter([xy[0]],[xy[1]],s=175,c='#2255d1' if net=='0' else '#e02a2a',edgecolors='white',linewidths=.5,zorder=3)
  ax.text(*xy,netlabels[net],color='white',ha='center',va='center',fontsize=5.4,zorder=5)
 label_map[role]={'net_labels':netlabels,'component_labels':component_labels}
 for cid,ns in graph.comp_to_nets.items(): assert cid in compcoords and all(n in coords for n in ns)
 ax.set_aspect('equal',adjustable='datalim');ax.margins(.18);ax.axis('off');ax.set_title('(a) 输入网络二部图' if role=='in' else '(b) 输出网络二部图',fontsize=11,fontweight='bold')
 ax=axes[1,col]
 subcells=[c for c in cells if (sum(p[0] for p in c)/len(c)<0)==(role=='in')]
 lines=[[points[a],points[b]] for i,(a,b) in edges.items() if edge_use[i]==1 and ((points[a][0]+points[b][0])/2<0)==(role=='in')]
 ax.add_collection(PolyCollection(subcells,facecolors='#e3aa5c',edgecolors='none',antialiaseds=False))
 ax.add_collection(LineCollection(lines,colors='#80582e',linewidths=.8))
 if role=='in':
  lumped(ax,'P2','P3','C6'); lumped(ax,'P6','P7','C9',.55); lumped(ax,'P6','P7','R1',-.55); bypass(ax,'P5','C7')
  markers=[('P1','RF IN',(-8,0),'right'),('P8','G (晶体管)',(8,0),'left'),('P4','VGS',(0,8),'center')]
 else:
  lumped(ax,'P12','P13','C10'); bypass(ax,'P11','C8')
  markers=[('P9','D (晶体管)',(-8,0),'right'),('P14','RF OUT',(8,0),'left'),('P10','VDD',(0,8),'center')]
 for pin,label,offset,align in markers:
  ax.annotate(label,pins[pin],xytext=offset,textcoords='offset points',ha=align,va='center',fontsize=6.5,fontweight='bold',color='#116842',zorder=10)
 ax.autoscale_view();ax.set_aspect('equal',adjustable='datalim');ax.margins(.12);ax.axis('off');ax.set_title('(c) 输入侧 ADS 版图' if role=='in' else '(d) 输出侧 ADS 版图',fontsize=11,fontweight='bold')

fig.legend(handles=[Line2D([0],[0],marker='o',color='w',markerfacecolor='#e02a2a',markersize=7,label='连接节点'),Line2D([0],[0],marker='o',color='w',markerfacecolor='#2255d1',markersize=7,label='接地'),Line2D([0],[0],marker='o',color='w',markerfacecolor='#202020',markersize=7,label='微带元件'),Line2D([0],[0],marker='o',color='w',markerfacecolor='#c87d24',markersize=7,label='集总器件'),Line2D([0],[0],marker='o',color='w',markerfacecolor='#16853d',markersize=7,label='端口')],loc='outside lower center',ncol=5,frameon=False,fontsize=8)
output=root/'paper_draft/zh/figures/Fig_V41_Graph_Layout.png'
(output.parent/'Fig_V41_Graph_Layout_labels.json').write_text(json.dumps(label_map,ensure_ascii=False,indent=2),encoding='utf8')
fig.savefig(output,dpi=240,facecolor='white',metadata={'Sources':json.dumps({**{k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in sources.items()},'momentum_mesh':hashlib.sha256(mesh_path.read_bytes()).hexdigest()})});plt.close(fig)
print(output)
for role,d in layouts.items(): print(role,len(d['graph'].components),'components',len(d['graph'].nets),'nets',sum(len(ns) for ns in d['graph'].comp_to_nets.values()),'incidences',len(d['polygons']),'copper polygons')
