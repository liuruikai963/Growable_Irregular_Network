"""网表驱动的统一铜箔几何；临时焊盘尺寸仅用于仿真，不作为加工文件。"""
import json
import re
import numpy as np
from typing import Any,List,Tuple,Optional
from collections import deque
from pathlib import Path
from shapely.geometry import box,Point,Polygon,LineString
from shapely.ops import unary_union
import config
from network_contract import graph_from_netlist,port_net,junctions,validate_graph_junctions


def network_layout(text,role,x0=0,lumped_pads=True,check=True):
    graph=graph_from_netlist(text,role) if isinstance(text,str) else text
    grounds=[n for n,node in graph.nets.items() if node.is_ground and n!='0']
    if grounds:
        from circuit_graph import NetNode
        graph=graph.clone()
        if '0' not in graph.nets: graph.add_net(NetNode('0',True))
        for node in grounds:
            for cid in list(graph.net_to_comps[node]):
                graph.disconnect(cid,node);graph.connect(cid,'0')
            del graph.nets[node];del graph.net_to_comps[node]
    validate_graph_junctions(graph)
    start=port_net(graph,'source' if role=='in' else 'drain')
    stop=port_net(graph,'gate' if role=='in' else 'rf')
    if not lumped_pads:
        if role!='out': raise ValueError('无器件焊盘的三端口边界仅用于输出网络')
        external_rf=stop
        blocks=[ns for cid,ns in graph.comp_to_nets.items()
            if graph.components[cid].comp_type=='C' and stop in ns and '0' not in ns]
        if len(blocks)!=1: raise ValueError('输出RF端必须经唯一隔直电容接入微带，不能猜测EM参考面')
        stop=next(n for n in blocks[0] if n!=external_rf)
        terminals={start,stop,external_rf,port_net(graph,'bias'),'0'}
        for cid,c in graph.components.items():
            if c.comp_type in ('C','R') and not set(graph.comp_to_nets[cid])<=terminals:
                raise ValueError(f'{cid}: 集总器件位于输出网内部，不能用当前三个外部端口替代')
    def links(n):
        for cid in sorted(graph.net_to_comps[n]):
            c=graph.components[cid];ns=graph.comp_to_nets[cid]
            if c.comp_type not in ('TL','C','R') or len(ns)!=2: continue
            if any(k in cid.lower() for k in ('bias','sis','stub','trap')): continue
            other=ns[1] if ns[0]==n else ns[0]
            if other!='0': yield cid,other
    queue=deque([(start,[])]);seen={start};path=None
    while queue:
        n,edges=queue.popleft()
        if n==stop: path=edges;break
        for cid,other in links(n):
            if other not in seen: seen.add(other);queue.append((other,edges+[(cid,n,other)]))
    if path is None: raise ValueError(f'{role}: 找不到完整主通路')
    coords={start:(x0,0)};widths={};metal=[];used=set();labels=[];segments={}
    def width(n):
        return max([float(graph.components[c].params['W']) for c in graph.net_to_comps[n]
            if graph.components[c].comp_type=='TL'] or [config.EM_PAD_WIDTH_MM])
    def main_width(n):
        return max([float(graph.components[c].params['W']) for c,a,b in path
            if n in (a,b) and graph.components[c].comp_type=='TL'] or [width(n)])
    for cid,a,b in path:
        c=graph.components[cid];xa,ya=coords[a]
        length=float(c.params['L']) if c.comp_type=='TL' else 2*config.EM_PAD_LENGTH_MM+config.EM_PAD_GAP_MM
        coords[b]=(xa+length,ya)
        if c.comp_type=='TL':
            w=float(c.params['W']);segments[cid]=box(xa,ya-w/2,xa+length,ya+w/2)
            metal.append(segments[cid]);used.add(cid)
            labels.append(dict(name=cid,x=xa+length/2,y=ya,w=w,l=length));widths[a]=widths[b]=w
    # 支路根部起点位于主干边缘，长度不再重复包含主干半宽。
    pending=[c for c in graph.components if graph.components[c].comp_type=='TL' and c not in used]
    for _ in range(len(pending)+1):
        progress=False
        for cid in pending[:]:
            ns=graph.comp_to_nets[cid];known=[n for n in ns if n in coords]
            if len(known)!=1: continue
            a=known[0];b=ns[1] if ns[0]==a else ns[0];c=graph.components[cid]
            x,y=coords[a];sign=1 if 'bias' in cid.lower() else int(c.params.get('layout_side',-1))
            if sign not in (-1,1): raise ValueError(f'{cid}: 支路方向无效')
            root=a in {edge[1] for edge in path}|{stop}
            yedge=y+sign*main_width(a)/2 if root else y
            w=float(c.params['W']);length=float(c.params['L']);yb=yedge+sign*length
            segments[cid]=box(x-w/2,min(yedge,yb),x+w/2,max(yedge,yb))
            metal.append(segments[cid])
            coords[b]=(x,yb);widths[b]=w;used.add(cid);pending.remove(cid);progress=True
            labels.append(dict(name=cid,x=x,y=(yedge+yb)/2,w=w,l=length))
        if not pending: break
        if not progress: raise ValueError(f'{role}: 无法几何布置微带 {pending}')
    # 接头中心区域和 MLIN 共用同一总中心距，铜箔不额外延长。
    # 版本37重构: 废除随意补铜，正规构建显式 MTEE / MCROSS 微带连接单元 (消除线宽突变时的多余铜箔悬翼)
    connections = {}
    for j in junctions(graph):
        x, y = coords[j['net']]
        root = max(j['widths'][2:])
        left_ws = [float(graph.components[c].params['W']) for c in j['main']
                   if c in segments and segments[c].bounds[2] <= x + 1e-6]
        right_ws = [float(graph.components[c].params['W']) for c in j['main']
                    if c in segments and segments[c].bounds[0] >= x - 1e-6]
        w_left = left_ws[0] if left_ws else (right_ws[0] if right_ws else j['widths'][0])
        w_right = right_ws[0] if right_ws else (left_ws[0] if left_ws else j['widths'][1])
        if abs(w_left - w_right) < 1e-6:
            connections[j['net']] = box(x - root / 2, y - w_left / 2, x + root / 2, y + w_left / 2)
        else:
            connections[j['net']] = unary_union([
                box(x - root / 2, y - w_left / 2, x, y + w_left / 2),
                box(x, y - w_right / 2, x + root / 2, y + w_right / 2)
            ])
        metal.append(connections[j['net']])
    if check:
        validate_copper_segments(graph,segments,coords,connections,{c for c,_,_ in path})
    exposed=set();lumped=[];ground_pads=[]
    for cid,c in graph.components.items():
        if c.comp_type not in ('C','R'): continue
        ns=graph.comp_to_nets[cid]
        lumped.append(dict(name=cid,type=c.comp_type,nodes=ns,value=float(c.params[c.comp_type])))
        if not lumped_pads: continue
        if '0' in ns:
            signal=next(n for n in ns if n!='0');xg,yg=coords[signal]
            sign=1 if yg>=0 else -1
            yg+=sign*(config.EM_PAD_GAP_MM+1.5*config.EM_PAD_LENGTH_MM)
            ground_pads.append(dict(x=xg,y=yg,width=config.EM_PAD_WIDTH_MM,length=config.EM_PAD_LENGTH_MM))

        for n in ns:
            if n=='0': continue
            if n not in coords: raise ValueError(f'{cid}: 器件节点没有物理坐标 {n}')
            exposed.add(n);x,y=coords[n]
            dx=config.EM_PAD_LENGTH_MM
            if '0' in ns:
                sign=1 if y>=0 else -1
                metal.append(box(x-config.EM_PAD_WIDTH_MM/2,min(y,y+sign*dx),
                    x+config.EM_PAD_WIDTH_MM/2,max(y,y+sign*dx)))
            else:
                other=ns[1] if ns[0]==n else ns[0]
                direction=1 if coords[other][0]>x else -1
                metal.append(box(min(x,x+direction*dx),y-config.EM_PAD_WIDTH_MM/2,
                    max(x,x+direction*dx),y+config.EM_PAD_WIDTH_MM/2))
    port_nodes=[start,stop,port_net(graph,'bias')]
    exposed.update(port_nodes)
    copper=unary_union(metal)
    if not copper.is_valid: raise ValueError('铜箔多边形无效')
    polygons=list(copper.geoms) if copper.geom_type=='MultiPolygon' else [copper]
    for item in lumped if lumped_pads else []:
        if '0' not in item['nodes']:
            a,b=item['nodes']
            if any(poly.covers(Point(coords[a])) and poly.covers(Point(coords[b])) for poly in polygons):
                raise ValueError(f"{item['name']}: 集总器件两端被铜箔短接")
    for pad in ground_pads:
        ground=box(pad['x']-pad['width']/2,pad['y']-pad['length']/2,
            pad['x']+pad['width']/2,pad['y']+pad['length']/2)
        if ground.distance(copper)<config.EM_PAD_GAP_MM-1e-6:
            raise ValueError('接地焊盘与信号铜箔间距不足')
    # 每个暴露节点只建立一个对地端口；器件两个端子分属独立铜箔。
    ports=[]
    for n in sorted(exposed) if lumped_pads else port_nodes:
        x,y=coords[n];w=min(main_width(n),config.EM_PAD_WIDTH_MM) if lumped_pads else main_width(n)
        # 三通中心不做端口；外部端口或器件焊盘端面为参考面。
        for j in junctions(graph):
            if j['net']==n and len(j['main'])==1 and n==start:
                x-=max(j['widths'][2:])/2
        ports.append(dict(net=n,x=x,y=y,width=w,axis='Y' if abs(y)>1e-9 else 'X'))
    if not lumped_pads and len(polygons)!=1:
        raise ValueError('输出三端口铜箔必须连通，禁止将断路作为有效微带网络')
    return dict(role=role,graph=graph,polygons=polygons,ports=ports,coords=coords,segments=segments,connections=connections,
        lumped=lumped,ground_pads=ground_pads,labels=labels,length=coords[stop][0]-x0)


def validate_copper_segments(graph,segments,coords,connections,horizontal):
    """Only the explicitly represented junction/endpoint may join copper."""
    tolerance=config.TL_DIMENSION_RESOLUTION_MM/2
    gap=config.COPPER_MIN_CLEARANCE_MM
    if gap<0: raise ValueError('铜箔最小间距不得为负')
    items=[(cid,shape,set(graph.comp_to_nets[cid])) for cid,shape in segments.items()]
    items += [('junction:'+node,shape,{node}) for node,shape in connections.items()]
    for i,(cid,shape,nodes) in enumerate(items):
        for other,second,other_nodes in items[i+1:]:
            shared=nodes & other_nodes
            a,b=shape,second
            if shared:
                regions=[]
                for node in shared:
                    x,y=coords[node]
                    if node in connections:
                        regions.append(connections[node])
                    else:
                        w=max(graph.components[c].params['W'] for c in graph.net_to_comps[node]
                              if graph.components[c].comp_type=='TL')
                        regions.append(box(x-tolerance,y-w/2,x+tolerance,y+w/2) if cid in horizontal
                            else box(x-w/2,y-tolerance,x+w/2,y+tolerance))
                allowed=unary_union(regions).buffer(tolerance)
                if not shape.intersection(second).difference(allowed).is_empty:
                    raise ValueError(f'接头区域外额外搭接: {cid} / {other}')
                a=shape.difference(allowed.buffer(gap));b=second.difference(allowed.buffer(gap))
            elif shape.intersects(second):
                overlap=shape.intersection(second)
                raise ValueError(f'非相邻微带额外接触: {cid} / {other}, overlap={overlap.area:.9g} mm^2, bounds={overlap.bounds}')
            if not a.is_empty and not b.is_empty and a.distance(b)+tolerance<gap:
                raise ValueError(f'铜箔间距不足: {cid} / {other}, gap={a.distance(b):.9g} mm < {gap}')


def validate_geometry(graph,role):
    from microstrip import validate_dimensions
    for comp_id, comp in graph.components.items():
        if comp.comp_type=='TL': validate_dimensions(float(comp.params['W']), float(comp.params['L']), comp_id=comp_id)
    layout = network_layout(graph,role)
    from ads_translator import ADSNetlistTranslator
    ADSNetlistTranslator().generate_elements(graph)
    return layout


def geometry_step(current,proposal,role):
    """Find a feasible step for the whole proposal; never score a different vector silently."""
    if current.comp_to_nets!=proposal.comp_to_nets:
        raise ValueError('几何回退只适用于同一拓扑；新增支路须单独建立合法初值')
    def valid(graph):
        try:
            validate_geometry(graph,role)
            from ads_translator import ADSNetlistTranslator
            ADSNetlistTranslator().generate_elements(graph)
            return True
        except ValueError:
            return False
    if valid(proposal): return proposal
    if not valid(current): raise ValueError('几何搜索初值无效，必须从合法检查点重新生长')
    low,high=0.0,1.0;best=None
    for _ in range(config.GEOMETRY_BACKTRACK_STEPS):
        fraction=(low+high)/2;trial=current.clone()
        for cid,comp in trial.components.items():
            if comp.comp_type=='TL':
                for param in ('W','L'):
                    a=float(comp.params[param]);b=float(proposal.components[cid].params[param])
                    comp.params[param]=round(a+fraction*(b-a),6)
        if valid(trial): low=fraction;best=trial
        else: high=fraction
    if best is not None and all(c.params==current.components[cid].params for cid,c in best.components.items()):
        return None
    return best


def prepare_geometry_seed(graph,role):
    """Place a newly grown stepped branch beyond nearby copper using its actual footprint."""
    for junction in junctions(graph):
        root=junction['branch']
        if 'sis' not in root.lower(): continue
        branch_nodes=set(graph.comp_to_nets[root]);branch_ids={root};changed=True
        while changed:
            changed=False
            for cid,comp in graph.components.items():
                if comp.comp_type=='TL' and any(k in cid.lower() for k in ('sis','stub','trap')) and cid not in branch_ids and branch_nodes.intersection(graph.comp_to_nets[cid]):
                    branch_ids.add(cid);branch_nodes.update(graph.comp_to_nets[cid]);changed=True
        for _ in range(len(graph.components)):
            layout=network_layout(graph,role,check=False)
            needed=0.0;gap=config.COPPER_MIN_CLEARANCE_MM
            for cid in branch_ids-{root}:
                shape=layout['segments'][cid]
                for other,obstacle in layout['segments'].items():
                    if other in branch_ids or set(graph.comp_to_nets[cid])&set(graph.comp_to_nets[other]): continue
                    if shape.distance(obstacle)<gap:
                        side=int(graph.components[root].params.get('layout_side',-1))
                        needed=max(needed,(shape.bounds[3]-obstacle.bounds[1] if side<0
                                           else obstacle.bounds[3]-shape.bounds[1])+gap)
            if needed<=0: break
            amount=needed+config.TL_DIMENSION_RESOLUTION_MM
            graph.components[root].params['L']+=amount
            graph.components[root].params['geometry_seed_extension_mm']=graph.components[root].params.get('geometry_seed_extension_mm',0)+amount
    validate_geometry(graph,role)
    return graph


def board_layout(input_text,output_text):
    inn=network_layout(input_text,'in')
    out=network_layout(output_text,'out',inn['length']+config.EM_DEVICE_GAP_MM)
    # 输入偏置与输出偏置按实际 x 定位，不把整板简化为单一最大铜箔岛。
    polys=inn['polygons']+out['polygons']
    return dict(networks=[inn,out],polygons=polys,bounds=unary_union(polys).bounds)


def validate_port_contacts(net):
    copper=unary_union(net['polygons'])
    for p in net['ports']:
        x,y,w=p['x'],p['y'],p['width']
        edge=LineString([(x,y-w/2),(x,y+w/2)] if p['axis']=='X' else [(x-w/2,y),(x+w/2,y)])
        if not copper.covers(edge):
            raise ValueError(f"{net['role']}端口 {p['net']} 与信号铜箔未完整接触，禁止启动HFSS")


def draw_copper_polygons(ax,polygons,**style):
    """Draw the model's exact exterior and hole rings, without rebuilding copper."""
    from matplotlib.path import Path as PlotPath
    from matplotlib.patches import PathPatch
    from shapely.geometry.polygon import orient
    artists=[]
    for polygon in polygons:
        polygon=orient(polygon,sign=1)
        rings=[polygon.exterior,*polygon.interiors]
        paths=[PlotPath(list(r.coords),[PlotPath.MOVETO]+[PlotPath.LINETO]*(len(r.coords)-2)+[PlotPath.CLOSEPOLY]) for r in rings]
        artist=PathPatch(PlotPath.make_compound_path(*paths),**style)
        ax.add_patch(artist);artists.append(artist)
    return artists


def render_joint_layouts(input_path,output_path,out_dir,board=None):
    """按真实铜箔绘制解释图；器件符号不是铜箔，网表尺寸独立列示。"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as PatchPolygon
    if board is None: board=board_layout(Path(input_path).read_text(encoding='utf8'),Path(output_path).read_text(encoding='utf8'))
    target=Path(out_dir);target.mkdir(parents=True,exist_ok=True)
    dimensions={}
    for role,path in [('in',input_path),('out',output_path)]:
        dimensions[role]={}
        for line in Path(path).read_text(encoding='utf8').splitlines():
            if line.startswith('MLIN:'):
                cid=line.split()[0].split(':',1)[1]
                dimensions[role][cid]=[float(re.search(rf'\b{k}=([\d.eE+-]+)',line)[1]) for k in ('W','L')]
    views=[('input_layout',[n for n in board['networks'] if n['role']=='in'],'输入网络'),
        ('output_layout',[n for n in board['networks'] if n['role']=='out'],'输出网络'),
        ('joint_layout',board['networks'],'输入与输出网络')]
    style={'font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False,'font.size':10}
    with plt.rc_context(style):
      for name,nets,title in views:
        if not nets: continue
        fig=plt.figure(figsize=(18,10),facecolor='white')
        grid=fig.add_gridspec(1,2,width_ratios=[1.8,1],left=.055,right=.98,bottom=.13,top=.86,wspace=.12)
        ax=fig.add_subplot(grid[0,0]);detail=fig.add_subplot(grid[0,1]);detail.axis('off')
        fig.suptitle('阶段三网表版图 · '+title,x=.055,y=.965,ha='left',fontsize=21,fontweight='bold',color='#20364b')
        fig.text(.055,.915,'铜箔按实际比例绘制  |  深橙铜箔：普通微带线 (MLIN)  |  浅亮黄色：MTEE 物理三通微带单元  |  蓝色：集总器件',color='#526474',fontsize=11)
        rows=[];device_lines=[];main_labels=[];branch_labels=[];overlaps=[]
        for net in nets:
            role=net['role'];prefix='I' if role=='in' else 'O';graph=net['graph'];coords=net.get('coords',{})
            draw_copper_polygons(ax,net['polygons'],facecolor='#d89a47',edgecolor='#765023',lw=.9,zorder=2)
            # 绘制每段微带线自身独立实体边界，确保相邻 MLIN (如 TL_main, TL_split_5) 完整保留其标称长度与边界，绝不与 MTEE 混淆
            for cid, poly in net.get('segments', {}).items():
                draw_copper_polygons(ax, [poly], facecolor='none', edgecolor='#765023', lw=1.1, linestyle='-', zorder=4)
            junction_cells = list(net.get('connections', {}).values())
            if junction_cells:
                flat_cells = []
                for jc in junction_cells:
                    if jc.geom_type == 'MultiPolygon': flat_cells.extend(jc.geoms)
                    else: flat_cells.append(jc)
                # MTEE 物理三通单元：以纯净浅金黄色与清晰虚线边框区隔显示（无遮挡文字，纯色彩区分）
                draw_copper_polygons(ax, flat_cells, facecolor='#FFF59D', edgecolor='#E65100', lw=1.5, linestyle='--', alpha=0.55, zorder=5)
            for p in net['ground_pads']:
                ax.add_patch(PatchPolygon(list(box(p['x']-p['width']/2,p['y']-p['length']/2,
                    p['x']+p['width']/2,p['y']+p['length']/2).exterior.coords),facecolor='#d89a47',edgecolor='#765023',lw=.9,zorder=2))
                ax.plot(p['x'],p['y'],marker='o',ms=2.5,color='#234e70',zorder=5)
                yg=p['y']+.6
                ax.plot([p['x'],p['x']],[p['y'],yg],color='#234e70',lw=1,zorder=5)
                for j,w in enumerate((.5,.32,.14)): ax.plot([p['x']-w/2,p['x']+w/2],[yg+j*.12]*2,color='#234e70',lw=1,zorder=5)
            for i,label in enumerate(net['labels']):
                tag=f'{prefix}{i+1:02d}';w,l=dimensions[role].get(label['name'],[label['w'],label['l']])
                rows.append([tag,label['name'],f'{w:.6f}',f'{l:.6f}'])
                (main_labels if abs(label['y'])<1e-6 else branch_labels).append((label,tag))
            # 并联 R/C 共用同一对焊盘，分别画两条符号支路，禁止画成串联。
            groups={}
            for item in net.get('lumped',[]): groups.setdefault(tuple(sorted(item['nodes'])),[]).append(item)
            for ns,items in groups.items():
                if '0' in ns:
                    signal=next(n for n in ns if n!='0')
                    if signal not in coords or not net['ground_pads']: continue
                    a=np.array(coords[signal],dtype=float)
                    pad=min(net['ground_pads'],key=lambda p:(p['x']-a[0])**2+(p['y']-a[1])**2)
                    b=np.array([pad['x'],pad['y']]);direction=(b-a)/np.linalg.norm(b-a)
                    a=a+direction*config.EM_PAD_LENGTH_MM;b=b-direction*config.EM_PAD_LENGTH_MM/2
                else:
                    if any(n not in coords for n in ns): continue
                    a,b=[np.array(coords[n],dtype=float) for n in ns]
                    direction=(b-a)/np.linalg.norm(b-a)
                    a=a+direction*config.EM_PAD_LENGTH_MM;b=b-direction*config.EM_PAD_LENGTH_MM
                normal=np.array([-direction[1],direction[0]]);mid=(a+b)/2;span=np.linalg.norm(b-a)
                for k,item in enumerate(items):
                    shift=normal*(k-(len(items)-1)/2)*1.1;aa=a+shift;bb=b+shift;cc=mid+shift
                    color='#176ca4';gap=min(span*.24,.12)
                    for u,v in ((a,aa),(b,bb),(aa,cc-direction*gap/2),(cc+direction*gap/2,bb)):
                        ax.plot([u[0],v[0]],[u[1],v[1]],color=color,lw=1.2,zorder=6)
                    if item['type']=='C':
                        for sign in (-1,1):
                            c=cc+sign*direction*gap/2;ends=[c-normal*.34,c+normal*.34]
                            ax.plot([e[0] for e in ends],[e[1] for e in ends],color=color,lw=1.5,zorder=6)
                    else:
                        corners=[cc-direction*gap/2-normal*.2,cc+direction*gap/2-normal*.2,
                            cc+direction*gap/2+normal*.2,cc-direction*gap/2+normal*.2]
                        ax.add_patch(PatchPolygon(corners,facecolor='white',edgecolor=color,lw=1.2,zorder=6))
                tag=f'{prefix}D{len([x for x in device_lines if x.startswith(prefix)])+1}'
                desc=' ∥ '.join(f"{item['name']} = {item['value']:g} {'pF' if item['type']=='C' else 'Ω'}" for item in items)
                device_lines.append(tag+'  '+desc)
                offset=(12,0) if abs(direction[1])>.5 else (0,19)
                ax.annotate(tag,mid,xytext=offset,textcoords='offset points',ha='left' if offset[0] else 'center',va='center',
                    fontsize=9,color='#176ca4',bbox=dict(fc='white',ec='none',pad=1),arrowprops=dict(arrowstyle='-',color='#176ca4',lw=.7),zorder=8)
            names=('source','gate','bias') if role=='in' else ('drain','rf','bias')
            descriptions=('RF 输入','Gate','VGS') if role=='in' else ('Drain','RF 输出（隔直后）','VDD')
            for i,(port_name,desc) in enumerate(zip(names,descriptions)):
                node=port_net(graph,port_name);p=next((p for p in net['ports'] if p['net']==node),None)
                point=(p['x'],p['y']) if p else coords.get(node)
                if point is None: continue
                tag=f'{prefix}-P{i+1}';dx,dy=((-30,14),(30,-12),(0,28))[i]
                ax.plot(*point,'o',ms=4,mfc='white',mec='#204b70',mew=1.2,zorder=9)
                ax.annotate(tag,point,xytext=(dx,dy),textcoords='offset points',ha='center',fontsize=9,color='#204b70',
                    bbox=dict(fc='white',ec='#c7d6e3',boxstyle='round,pad=.25'),arrowprops=dict(arrowstyle='-',color='#204b70',lw=.8),zorder=9)
                device_lines.append(f'{tag}  {desc}')
            if role=='out' and coords:
                rf=port_net(graph,'rf')
                block=next((item for item in net.get('lumped',[]) if item['type']=='C' and rf in item['nodes'] and '0' not in item['nodes']),None)
                if block:
                    node=next(n for n in block['nodes'] if n!=rf);point=coords[node]
                    ax.plot(*point,marker='D',ms=4,mfc='white',mec='#7951a1',zorder=10)
                    ax.annotate('EM-P2',point,xytext=(-32,39),textcoords='offset points',ha='center',color='#7951a1',fontsize=9,
                        bbox=dict(fc='white',ec='#d8c8e8',pad=2),arrowprops=dict(arrowstyle='-',color='#7951a1',lw=.9),zorder=10)
                    device_lines.append('EM-P2  输出 S3P 的 RF 参考面（隔直前）')
                    device_lines.append('EM-P1 / EM-P3 与 O-P1 / O-P3 共用参考面')
            # 把已知额外搭接画出来，显示图不能掩盖实际几何问题。
            for i,a_label in enumerate(net['labels']):
                def footprint(label):
                    x,y,w,l=(label[k] for k in ('x','y','w','l'))
                    return box(x-l/2,y-w/2,x+l/2,y+w/2) if abs(y)<1e-6 else box(x-w/2,y-l/2,x+w/2,y+l/2)
                for b_label in net['labels'][i+1:]:
                    if set(graph.comp_to_nets[a_label['name']]) & set(graph.comp_to_nets[b_label['name']]): continue
                    overlap=footprint(a_label).intersection(footprint(b_label))
                    if overlap.area>1e-12:
                        ax.add_patch(PatchPolygon(list(overlap.exterior.coords),fc='#db3742',ec='#a81726',alpha=.85,hatch='////',zorder=7))
                        overlaps.append(f"{a_label['name']} × {b_label['name']}：{overlap.area:.3f} mm²")
        x0,y0,x1,y1=unary_union([p for net in nets for p in net['polygons']]).bounds
        width=max(x1-x0,10);height=max(y1-y0,10)
        for labels,above in ((main_labels,False),(branch_labels,True)):
            labels.sort(key=lambda item:(item[0]['x'],item[0]['y']))
            slots=np.linspace(x0+.04*width,x1-.04*width,len(labels)) if len(labels)>1 else [(x0+x1)/2]
            for i,((label,tag),x) in enumerate(zip(labels,slots)):
                y=y1+3+(i%2)*2 if above else y0-3-(i%2)*2
                ax.annotate(tag,(label['x'],label['y']),xytext=(x,y),ha='center',va='center',fontsize=9,color='#3c4b56',
                    bbox=dict(fc='white',ec='#dce3e9',pad=1.8),arrowprops=dict(arrowstyle='-',lw=.6,color='#82919c'),zorder=8)
        ax.set_xlim(x0-.1*width,x1+.1*width);ax.set_ylim(y0-8,y1+9)
        ax.set_aspect('equal');ax.set_xlabel('x (mm)',labelpad=10);ax.set_ylabel('y (mm)')
        ax.grid(color='#e8edf1',lw=.5,zorder=0)
        for spine in ax.spines.values(): spine.set_color('#c7d1da')
        import matplotlib.patches as mpatches
        legend_elements = [
            mpatches.Patch(facecolor='#d89a47', edgecolor='#765023', label='普通微带传输线 (MLIN · 完整标称尺寸)'),
            mpatches.Patch(facecolor='#FFF59D', edgecolor='#E65100', linestyle='--', label='MTEE 物理三通单元 (MTEE Cell 接口参考面)'),
            mpatches.Patch(facecolor='white', edgecolor='#176ca4', linestyle='--', label='ADS 集总器件连接示意'),
        ]
        ax.legend(handles=legend_elements, loc='upper left', framealpha=0.92, fontsize=9.5)
        table_height=min(.6,.034*(len(rows)+1))
        detail.text(0,1,'微带尺寸 · 与原始 ADS 网表一致',fontsize=12,fontweight='bold',color='#20364b')
        table=detail.table(cellText=rows,colLabels=['编号','微带实例','W / mm','L / mm'],cellLoc='left',colLoc='left',
            colWidths=[.12,.5,.19,.19],bbox=[0,.97-table_height,1,table_height])
        table.auto_set_font_size(False);table.set_fontsize(9.5)
        for (r,c),cell in table.get_celld().items():
            cell.set_edgecolor('#e3e9ee');cell.set_linewidth(.5);cell.set_facecolor('#eef3f7' if r==0 else ('#f7f9fb' if r%2 else 'white'))
            if r==0: cell.get_text().set_weight('bold')
        y=.94-table_height
        detail.text(0,y,'器件与端口',fontsize=12,fontweight='bold',color='#20364b',va='top');y-=.045
        for line in device_lines:
            detail.text(0,y,line,fontsize=8.8,va='top',color='#234e70' if 'D' in line.split()[0] else '#3c4b56');y-=.025
        if overlaps:
            fig.text(.055,.058,'待核对的铜箔重叠：'+'；'.join(overlaps),fontsize=10,color='#ad2430')
        else:
            fig.text(.055,.058,'编号对应右表；蓝色符号说明器件连接，不代表跨缝补铜。',fontsize=10,color='#526474')
        fig.text(.055,.025,f'器件安装间隙 {config.EM_PAD_GAP_MM:g} mm；电容沿用阶段三理想模型。L 为网表 MLIN 长度，接头参考面由共享几何处理。',fontsize=9,color='#697986')
        import hashlib
        sources={str(Path(p).resolve()):hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (input_path,output_path)}
        fig.savefig(target/(name+'.png'),dpi=240,facecolor='white',metadata={'Source':json.dumps(sources)});plt.close(fig)
    return board


def fillet_polygon_vertices(
    coords: List[Tuple[float, float]],
    radius: Any = 0.30,
    exclude_pred: Optional[Any] = None,
    num_pts: int = 8
) -> List[Tuple[float, float]]:
    """
    对多边形闭合环实施标准 2D CAD 顶点圆角处理 (Canonical Fillet):
    将折角顶点替换为与相邻两边相切的圆弧，使折角平滑过渡。
    支持自适应线宽比例倒角 (支持传入浮点数或 callable(x, y) -> float)。
    消除外凸尖角与内凹拐角的 90° 直角突变 (复刻 Chen 等 IEEE T-MTT 2026 顶刊实物方案)。
    exclude_pred: callable(x, y) -> bool, 判定是否跳过圆角 (如射频与直流物理端口平截切口)
    """
    pts = coords[:-1] if (len(coords) > 1 and coords[0] == coords[-1]) else list(coords)
    N = len(pts)
    new_pts = []

    for i in range(N):
        curr = np.array(pts[i], dtype=float)
        prev = np.array(pts[(i - 1) % N], dtype=float)
        nxt = np.array(pts[(i + 1) % N], dtype=float)

        if exclude_pred and exclude_pred(curr[0], curr[1]):
            new_pts.append(tuple(curr))
            continue

        # 动态解析局部自适应倒角半径
        if callable(radius):
            r_val = float(radius(curr[0], curr[1]))
        else:
            r_val = float(radius)

        if r_val <= 1e-4:
            new_pts.append(tuple(curr))
            continue

        v1 = prev - curr
        v2 = nxt - curr
        l1 = np.linalg.norm(v1)
        l2 = np.linalg.norm(v2)
        if l1 < 1e-4 or l2 < 1e-4:
            new_pts.append(tuple(curr))
            continue

        u1 = v1 / l1
        u2 = v2 / l2

        cross_z = u1[0] * u2[1] - u1[1] * u2[0]
        dot_val = np.clip(np.dot(u1, u2), -1.0, 1.0)

        # 直线边缘跳过
        if abs(cross_z) < 1e-3 and dot_val < -0.99:
            new_pts.append(tuple(curr))
            continue

        theta = np.arccos(dot_val)
        if theta < 0.05 or theta > np.pi - 0.05:
            new_pts.append(tuple(curr))
            continue

        d = r_val / np.tan(theta / 2.0)
        d = min(d, l1 * 0.45, l2 * 0.45)
        actual_r = d * np.tan(theta / 2.0)

        p_tan1 = curr + d * u1
        p_tan2 = curr + d * u2

        bisector = u1 + u2
        norm_b = np.linalg.norm(bisector)
        if norm_b < 1e-4:
            new_pts.append(tuple(curr))
            continue
        bisector_u = bisector / norm_b

        center_dist = actual_r / np.sin(theta / 2.0)
        arc_center = curr + center_dist * bisector_u

        ang1 = np.arctan2(p_tan1[1] - arc_center[1], p_tan1[0] - arc_center[0])
        ang2 = np.arctan2(p_tan2[1] - arc_center[1], p_tan2[0] - arc_center[0])

        diff = ang2 - ang1
        while diff > np.pi:
            diff -= 2 * np.pi
        while diff < -np.pi:
            diff += 2 * np.pi

        angles = np.linspace(ang1, ang1 + diff, num_pts)
        new_pts.append(tuple(p_tan1))
        for a in angles[1:-1]:
            new_pts.append((arc_center[0] + actual_r * np.cos(a),
                            arc_center[1] + actual_r * np.sin(a)))
        new_pts.append(tuple(p_tan2))

    new_pts.append(new_pts[0])
    return new_pts



def apply_board_fillets(board):
    """复用既有切线圆角，固定所有外部端口和器件参考面，逐岛检查拓扑。"""
    from shapely.geometry import Polygon
    if config.CORNER_STYLE!='filleted': return board
    minimum=min(c.params['W'] for n in board['networks'] for c in n['graph'].components.values() if c.comp_type=='TL')
    radius=min(config.FILLET_RADIUS_MAIN_MAX_MM,config.FILLET_RADIUS_BRANCH_MAX_MM,minimum*.2)
    all_polygons=[]
    for net in board['networks']:
        def protected(x,y):
            return any(abs(x-p['x'])<=p['width']/2+radius and abs(y-p['y'])<=p['width']/2+radius for p in net['ports'])
        updated=[]
        for poly in net['polygons']:
            new=Polygon(fillet_polygon_vertices(list(poly.exterior.coords),radius,protected),
                        [list(h.coords) for h in poly.interiors])
            if not new.is_valid or new.area<=0: raise ValueError('圆角生成无效铜箔')
            updated.append(new)
        union=unary_union(updated)
        count=len(union.geoms) if union.geom_type=='MultiPolygon' else 1
        if count!=len(net['polygons']): raise ValueError('圆角改变铜箔岛数量，存在短路或断路')
        net['polygons']=updated;all_polygons.extend(updated)
    board['polygons']=all_polygons
    board['corner_style']='filleted';board['fillet_radius_mm']=radius
    return board
