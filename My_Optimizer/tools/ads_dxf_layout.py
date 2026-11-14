"""Render an ADS DXF with a source-specific, reviewed placement manifest."""
from pathlib import Path
import argparse,hashlib,json,math,re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as Patch, Rectangle
from shapely.geometry import Polygon

parser=argparse.ArgumentParser(description='按已核对摆放配置绘制 ADS 导出铜图；不运行 HFSS')
parser.add_argument('--dxf',type=Path,required=True)
parser.add_argument('--netlist',type=Path,required=True)
parser.add_argument('--placement',type=Path,required=True)
parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'results'/'04_em_filleted_validation')
parser.add_argument('--clean',action='store_true',help='论文预览：隐藏坐标、网格和文字标注')
args=parser.parse_args();src=args.dxf;out=args.output
placement=json.loads(args.placement.read_text(encoding='utf8'))
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if digest(src)!=placement['source_sha256'] or digest(args.netlist)!=placement['netlist_sha256']:
    raise ValueError('DXF或网表与摆放配置不匹配，请重新核对，禁止沿用旧坐标')
lines=src.read_text(encoding='utf8',errors='replace').splitlines()
pairs=[(a.strip(),b.strip()) for a,b in zip(lines[::2],lines[1::2])]
if not any(pairs[i]==('9','$INSUNITS') and pairs[i+1]==('70','4') for i in range(len(pairs)-1)): raise ValueError('DXF units must be mm')
entities=[];entity=[]
for k,v in pairs:
    if k=='0':
        if entity:entities.append(entity)
        entity=[(k,v)]
    else:entity.append((k,v))
if entity:entities.append(entity)
blocks={};inside=None
for e in entities:
    kind=e[0][1];d=dict(e[1:])
    if kind=='BLOCK':inside=d.get('2')
    elif kind=='ENDBLK':inside=None
    elif kind=='LWPOLYLINE' and inside and d.get('8')=='cond':
        if int(d.get('70','0'))&1==0 or any(k=='42' and float(v)!=0 for k,v in e):raise ValueError('Unsupported contour')
        blocks.setdefault(inside,[]).append(list(zip([float(v) for k,v in e if k=='10'],[float(v) for k,v in e if k=='20'])))

delta=placement['translations_mm'];groups=placement['groups']
all_members=[n for members in groups.values() for n in members]
if len(all_members)!=len(set(all_members)) or set(all_members)!=set(delta):raise ValueError('输入输出分组与平移配置不一致')
net=args.netlist.read_text(encoding='utf8',errors='replace')
variables={m[1]:float(m[2]) for m in re.finditer(r'^\s*([A-Za-z]\w*)\s*=\s*([\d.eE+-]+)\s*$',net,re.M)}
dimensions={}
for m in re.finditer(r'^MLIN\w*:(\S+)\s+[^\n]*?\bW=([\w.+-]+)\s+mm\s+L=([\w.+-]+)\s+mm',net,re.M):
    def value(v):
        try:return float(v)
        except ValueError:
            if v not in variables:raise ValueError(f'网表变量未找到: {v}')
            return variables[v]
    dimensions[m[1]]=(value(m[2]),value(m[3]))
shapes=[];seen=set();inside=None
for e in entities:
    kind=e[0][1];d=dict(e[1:])
    if kind=='BLOCK':inside=d.get('2')
    elif kind=='ENDBLK':inside=None
    elif kind=='INSERT' and inside is None and d.get('2') in blocks:
        name=re.search(r'layout_([^_]+)_$',d['2']).group(1)
        if name not in delta or name in seen:raise ValueError(f'unexpected block {name}')
        seen.add(name);dx,dy=delta[name];x=float(d.get('10',0))+dx;y=float(d.get('20',0))+dy
        if any(abs(float(d.get(k,'1'))-1)>1e-12 for k in ('41','42','43')):raise ValueError(f'{name}: 缩放块未支持')
        angle=math.radians(float(d.get('50',0)));c,s=math.cos(angle),math.sin(angle)
        for vertices in blocks[d['2']]:
            if name.startswith('TL'):
                if name not in dimensions:raise ValueError(f'{name}: 网表缺少对应MLIN')
                w,l=dimensions[name];dx0=max(v[0] for v in vertices)-min(v[0] for v in vertices);dy0=max(v[1] for v in vertices)-min(v[1] for v in vertices)
                if abs(dx0-l)>0.002 or abs(dy0-w)>0.002:raise ValueError(f'{name}: DXF尺寸与网表不一致')
            poly=Polygon([(x+u*c-v*s,y+u*s+v*c) for u,v in vertices])
            if not poly.is_valid or poly.area<=0:raise ValueError(f'invalid {name}')
            shapes.append((name,poly,name.startswith('Tee')))
        e[:]=[(k,str(x) if k=='10' else str(y) if k=='20' else v) for k,v in e]
if seen!=set(delta):raise ValueError(f'missing {set(delta)-seen}')
for slots in placement['bodies'].values():
    for slot in slots:
        if not re.search(rf'^\s*[CR]:{re.escape(slot["name"])}\s',net,re.M):raise ValueError(f'网表缺少器件 {slot["name"]}')
out.mkdir(parents=True,exist_ok=True)
dxf=out/'liu_final_arranged_preview.dxf'
dxf.write_text(''.join(f'{k}\n{v}\n' for e in entities for k,v in e),encoding='utf8')
plt.rcParams['font.sans-serif']=['Microsoft YaHei'];plt.rcParams['axes.unicode_minus']=False
fig,axes=plt.subplots(1,2,figsize=(16,8),layout='constrained')
for ax,(role,side) in zip(axes,(('input','输入网络'),('output','输出网络'))):
    items=[item for item in shapes if item[0] in groups[role]]
    for name,p,tee in items:
        ax.add_patch(Patch(list(p.exterior.coords),closed=True,facecolor='#f5cf79' if tee else '#d89a47',edgecolor='#765023',linewidth=.7))
    for slot in placement['bodies'][role]:
        x,y,label=slot['x'],slot['y'],slot['name']
        ax.add_patch(Rectangle((x-.5,y-.25),1.0,.5,facecolor='#e3eaf0',edgecolor='#1674a6',linewidth=1.1,zorder=5))
        if not args.clean:
            ax.annotate(label,(x,y),xytext=(8,10 if label!='R1' else -14),textcoords='offset points',ha='left',fontsize=8,color='#12658a',arrowprops={'arrowstyle':'-','color':'#12658a'})
    ax.set_xlim(placement['view'][role]['x']);ax.set_ylim(placement['view'][role]['y'])
    ax.set_aspect('equal')
    if args.clean:
        ax.axis('off')
    else:
        ax.set_axisbelow(True);ax.grid(color='#e6ecf1');ax.set_xlabel('x (mm)');ax.set_ylabel('y (mm)');ax.set_title(side,fontsize=13)
png=out/'liu_final_0402_body_nominal.png';fig.savefig(png,dpi=180);plt.close(fig)
report={'source':str(src.resolve()),'source_sha256':digest(src),'netlist':str(args.netlist.resolve()),'netlist_sha256':digest(args.netlist),'placement':str(args.placement.resolve()),'placement_sha256':digest(args.placement),'derived_dxf':str(dxf.resolve()),'units':'mm','component_count':len(seen),'visual_slot_note':'Bodies are nominal 0402, 1.0 x 0.5 mm, only in PNG; not verified footprints. Pads, grounding, connectivity and fabrication not verified; DXF contains copper only.','no_hfss_or_hb':True,'translations_mm':delta}
(out/'arrangement_manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
(out/'reviewed_placement.json').write_text(json.dumps(placement,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps(report,ensure_ascii=False));print(png)
