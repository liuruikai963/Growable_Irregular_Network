from pathlib import Path
import sys,json,hashlib,re,collections,xml.etree.ElementTree as ET
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.patches import Rectangle, Circle, FancyArrowPatch, PathPatch
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from matplotlib.transforms import Affine2D
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
from board_geometry import network_layout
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

# Netlist labels define the graph. Copper numbers are growth stages shared with Fig. 8.
output = root/'paper_draft/zh/figures/Fig_V41_Graph_Layout.png'
label_map = json.loads(output.with_name(output.stem+'_labels.json').read_text(encoding='utf8'))
plt.rcParams.update({'font.family':['Times New Roman','SimSun'], 'axes.unicode_minus':False})
W,H = 87,74
fig = plt.figure(figsize=(W/25.4,H/25.4))
page = fig.add_axes([0,0,1,1], xlim=(0,W),ylim=(H,0))
page.axis('off')
ink,port,ground,cap,node = '#202020','#16853d','#2255d1','#e09f2d','#e02a2a'
fixed,copper = '#d3d7dc','#e3aa5c'

def text(ax,x,y,s,size=7.2,color=ink,align='center',**kw):
    if s.isascii():
        kw['fontfamily']='Times New Roman'
    ax.text(x,y,s,fontsize=size,color=color,va='center',ha=align,zorder=6,**kw)

def fitted_text(ax,x,y,label,width,height,color='white'):
    # Center the actual glyph outlines, including the two lines in a grown TL.
    path = TextPath((0,0),label,prop=FontProperties(family='Arial Narrow',weight='bold'))
    box = path.get_extents()
    scale = height/box.height
    transform = (Affine2D().translate(-box.x0-box.width/2,-box.y0-box.height/2)
                 .scale(min(width/box.width,scale),-scale if ax is page else scale).translate(x,y))
    ax.add_patch(PathPatch(path,transform=transform+ax.transData,fc=color,ec='none',zorder=6))

def graph_panel(role,left,title,nets,ports,stages):
    graph = layouts[role]['graph']
    ids = label_map[role]
    nodes = {k:nets[label] for k,label in ids['net_labels'].items()}
    labels = {**ids['net_labels'],**ids['component_labels']}
    assert set(nodes)==set(graph.nets) and set(graph.components)==set(ids['component_labels'])
    text(page,left+21,1.85,title,7.65)
    for key,links in graph.comp_to_nets.items():
        if len(links)==1:
            nodes[key]=ports[labels[key]]
        else:
            (x1,y1),(x2,y2)=[nodes[k] for k in links]
            offset={'C_Stab':-1.57,'R_Stab':1.57}.get(key,0)
            nodes[key]=((x1+x2)/2,(y1+y2)/2+offset)
        x,y=nodes[key]
        for i,n in enumerate(links):
            u,v=nodes[n]
            page.add_patch(FancyArrowPatch((left+x,y),(left+u,v),arrowstyle='-',
                           connectionstyle='arc3,rad='+str(.09 if i else -.09),shrinkA=0,shrinkB=0,
                           lw=.46,color='#777777',zorder=1))
    for key,(x,y) in nodes.items():
        name=labels[key]
        x+=left
        if name=='GND':
            color,r=ground,1.17
        elif name.startswith('N'):
            color,r=node,.88
        elif name.startswith('TL'):
            color,r=ink,1.01
        elif name in ('C','R'):
            color,r=cap,.9
        else:
            color,r=port,1.03
        page.add_patch(Circle((x,y),r,fc=color,ec='none',zorder=3))
        if name in stages:
            fitted_text(page,x,y-.366,name,1.42,.62)
            fitted_text(page,x,y+.409,str(stages[name]),.85,.66)
        else:
            fitted_text(page,x,y,name,1.64*r,.89*r)

# Reference arrangement: two shallow RF arcs, bias tees above and open stubs below.
# All branches and connections are supplied by the archived netlists.
graph_panel('in',.4,'(a) 输入网络二部图',
    {'N3':(3.4,18.6),'N11':(7.55,19.95),'N13':(11.75,21.1),'N10':(16.13,22.03),
     'N2':(20.63,21.74),'N14':(25.14,20.04),'N12':(29.72,21.42),'N0':(34.3,21.02),
     'N4':(38.9,19.15),'N9':(20.9,27.8),'N7':(34.3,27.06),'N8':(34.3,14.42),
     'N1':(24.65,12.5),'N6':(20.08,8.95),'GND':(15.08,8.08),'N5':(27.94,8.26)},
    {'IN':(1.15,18.02),'G':(41.12,18.67),'VGS':(29.6,6.18)},
    {'TL1':1,'TL5':2,'TL6':3,'TL7':3,'TL8':4,'TL9':5,'TL10':6,'TL11':6,'TL12':8})
graph_panel('out',44.6,'(b) 输出网络二部图',
    {'N3':(3.7,18.9),'N0':(10.0,21.42),'N2':(18,22.23),'N7':(26.13,21.14),
     'N8':(32.56,20.03),'N4':(38.41,18.1),'N9':(11.93,27.8),
     'N1':(19.48,13.0),'N6':(14.25,8.95),'GND':(9.05,8.08),'N5':(23.05,8.26)},
    {'D':(1.18,18.3),'OUT':(40.77,17.52),'VDD':(24.58,6.18)},
    {'TL1':1,'TL5':2,'TL6':3,'TL7':3,'TL8':4})

# Use the original seven-key legend beneath both layouts.
legend=[(node,'连接节点'),(ground,'接地'),(ink,'微带元件'),(cap,'集总器件'),
        (port,'端口'),(fixed,'固定接口'),(copper,'生长微带（数字为阶段）')]
x=1.35
for color,s in legend:
    if color in (fixed,copper):
        page.add_patch(Rectangle((x-.66,71.3),1.32,1.32,fc=color,ec='none'))
    else:
        page.add_patch(Circle((x,71.96),.66,fc=color,ec='none'))
    text(page,x+1.2,71.96,s,5.75,align='left')
    x+=len(s)*5.75*25.4/72+3.35

def layout_panel(role, left, bottom, title, pads, stages, devices):
    # Coordinates are in mm, in the original Momentum reference frame.
    ax = fig.add_axes([left/W,4.8/H,42/W,34/H],xlim=(bottom[0],bottom[0]+42/.90),
                     ylim=(bottom[1],bottom[1]+34/.90))
    ax.set_aspect('equal')
    ax.axis('off')
    text(page,21.4 if role=='in' else 65.6,34.5,title,7.65)
    def same_side(x):
        return (x<0)==(role=='in')
    polygons=[cell for cell in cells if same_side(sum(x for x,y in cell)/len(cell))]
    outline=[[points[a],points[b]] for i,(a,b) in edges.items()
             if edge_use[i]==1 and same_side((points[a][0]+points[b][0])/2)]
    ax.add_collection(PolyCollection(polygons,facecolors=copper,edgecolors='none',antialiaseds=False))
    for x,y in pads:
        ax.add_patch(Rectangle((x,y),1.6,1.6,fc=fixed,ec='none',zorder=2))
    ax.add_collection(LineCollection(outline,colors='#80582e',linewidths=.42,zorder=3))
    for x,y,s,tx,ty in stages:
        if (x,y)!=(tx,ty):
            ax.annotate('',xy=(tx,ty),xytext=(x,y),
                        arrowprops=dict(arrowstyle='-',shrinkA=0,shrinkB=3.9,lw=.48,color=ink))
            text(ax,tx,ty,str(s),6.2,'#263849',weight='bold')
        else:
            # Fit the knockout inside each strip, including the short input extension.
            width,height=(.77,1.19) if s==8 else (1.0,1.59)
            ax.add_patch(Rectangle((x-width/2,y-height/2),width,height,fc='white',ec='none',zorder=5))
            fitted_text(ax,x,y,str(s),width-.15,height-.23,'#263849')
    for a,b,s,offset,tx,ty in devices:
        x1,y1=pins[a]
        x2,y2=pins[b] if b else (x1+1.9,y1)
        x,y=(x1+x2)/2,(y1+y2)/2+offset
        ax.plot([x1,x1,x2,x2],[y1,y,y,y2],lw=.48,color=ink,zorder=4)
        ax.add_patch(Rectangle((x-.31,y-.21),.62,.42,fc='white',ec=ink,lw=.45,zorder=5))
        if not b:
            ax.plot([x2,x2],[y2-.4,y2+.4],lw=.52,color=ink)
        ax.plot([x,tx],[y,ty],lw=.37,c='#46535d',zorder=3)
        text(ax,tx,ty,s,6.4,bbox=dict(fc='white',ec='none',pad=.15))
    return ax

a = layout_panel('in',.35,(-35.5,-28.5),'(c) 输入侧 ADS 版图',
    [(-27.97,-19.239),(-11.797,-.328),(-10.197,-1.927)],
    [(-24.867,-18.44,8,-24.867,-18.44),(-22.25,-18.44,6,-22.25,-18.44),
     (-20,-20.99,6,-20,-20.99),(-15.4,-18.44,5,-15.4,-18.44),
     (-11,-9,2,-8.9,-9),(-7.6,-18.44,1,-7.6,-18.44),
     (-4.8,-11.4,4,-4.8,-11.4),(-3.4,-18.44,3,-3.4,-18.44),
     (-4.8,-25,3,-4.8,-25)],
    [('P2','P3','C6',0,-26,-22.2),('P6','P7','C9',.55,-9,-14),
     ('P6','P7','R1',-.55,-10,-22.8),('P5',None,'C7 / GND',0,-.55,-.1)])
b = layout_panel('out',44,(-4.9,-26.15),'(d) 输出侧 ADS 版图',
    [(30.3135,-19.2265),(18.2645,2.102),(19.8645,.502)],
    [(3.76,-18.43,1,3.76,-18.43),(7.4,-22.8,3,7.4,-22.8),
     (14,-18.43,3,14,-18.43),(19.06,-8,2,21.3,-8),(24.5,-18.43,4,24.5,-18.43)],
    [('P12','P13','C10',0,29.9,-22.1),('P11',None,'C8 / GND',0,29.5,2.45)])
for ax,x,y,s in [(a,-32.25,-18.44,'RF IN'),(a,-11,3.1,'VGS'),
                 (b,37.34,-18.43,'RF OUT'),(b,19.06,5.6,'VDD')]:
    text(ax,x,y,s,6.4,'#116842',weight='bold')
text(a,-1.75,-18.44,'G (晶体管)',5.1,'#116842',align='left')
text(b,1.64,-18.43,'D (晶体管)',5.1,'#116842',align='right')
pending = output.with_suffix('.pending.png')
fig.savefig(pending,dpi=900,facecolor='white',metadata={'Sources':json.dumps(
    {k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in {**sources,'momentum_mesh':mesh_path}.items()})})
plt.close(fig)
pending.replace(output)
