"""Latest saved input/output netlists: bipartite topology and shared copper layout."""
from pathlib import Path
import sys
import hashlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from collections import deque

ROOT=Path(__file__).resolve().parents[4]
sys.path[:0]=[str(ROOT/'My_Optimizer'),str(ROOT/'My_Optimizer/core'),str(ROOT/'My_Optimizer/tools')]
from circuit_schematic_renderer import CircuitSchematicRenderer
from circuit_graph import CircuitGraph,ComponentNode,NetNode
from board_geometry import network_layout
from network_contract import port_net
from matplotlib.patches import Rectangle, Circle

sys.path.insert(0,str(ROOT/'tools/figure_sources/methodology'))
from draw_growth_regions import draw_dc_connector

plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','Arial','DejaVu Sans'], 'axes.unicode_minus':False})


def draw_chen_style_2x2():
    folder=ROOT/'My_Optimizer/results'
    sources=[folder/'02_input_network/best_input_circuit.net',folder/'01_output_network/best_3port_circuit.net']
    fig,axes=plt.subplots(2,2,figsize=(12,8.6))
    fig.subplots_adjust(left=.02,right=.98,bottom=.07,top=.94,wspace=.12,hspace=.18)
    renderer=CircuitSchematicRenderer()
    for col,(source,role) in enumerate(zip(sources,('in','out'))):
        comps,name=renderer.parse_netlist_file(str(source))
        comps=[c for c in comps if c.comp_type!='MTEE']
        graph=CircuitGraph(name)
        for c in comps:
            graph.add_component(ComponentNode(c.comp_id,c.comp_type,dict(c.params)))
            for node in c.nets:
                if node not in graph.nets:graph.add_net(NetNode(node,node=='0'))
                graph.connect(c.comp_id,node)
        topo=renderer._analyze_topology(comps)
        net=network_layout(graph,role)
        # Actual component/net incidence graph; no frozen dimensions or topology.
        g={}
        edges=[]
        for c in comps:
            a=('C',c.comp_id);g.setdefault(a,[])
            for n in c.nets:
                b=('N',n);g.setdefault(b,[]);g[a].append(b);g[b].append(a);edges.append((a,b))
        ids=('P_Source','P_Gate') if role=='in' else ('P_Drain','P_RF_Out')
        start,end=('C',ids[0]),('C',ids[1])
        queue=deque([[start]]);seen={start}
        while queue:
            path=queue.popleft()
            if path[-1]==end:break
            for nxt in g[path[-1]]:
                if nxt not in seen:seen.add(nxt);queue.append(path+[nxt])
        pos={n:(i*1.5,0) for i,n in enumerate(path)}
        for root in path:
            for branch in g[root]:
                if branch in pos:continue
                sign=1 if any(k in str(branch).lower() for k in ('bias','vgs','vdd')) else -1
                queue=deque([(root,branch,sign)])
                while queue:
                    parent,node,direction=queue.popleft()
                    if node in pos:continue
                    px,py=pos[parent];pos[node]=(px,py+direction*1.5)
                    todo=[n for n in g[node] if n not in pos]
                    for j,nxt in enumerate(todo):
                        if len(todo)>1 and j:pos[nxt]=(px-1.6*j,py+direction*1.5)
                        else:queue.append((node,nxt,direction))
        # Any bypass leaf reached by a shared net is placed from its real neighbor.
        for node in g:
            if node not in pos:
                neighbor=next(n for n in g[node] if n in pos)
                px,py=pos[neighbor];pos[node]=(px-1.6,py)
        ax=axes[0,col];ax.axis('off')
        for a,b in edges:
            ax.plot([pos[a][0],pos[b][0]],[pos[a][1],pos[b][1]],color='#485565',lw=1.4,zorder=1)
        netnames={n:f'N{i+1}' for i,n in enumerate(graph.nets) if n!='0'}
        tlindex={c.comp_id:i+1 for i,c in enumerate(c for c in comps if c.comp_type=='TL')}
        for n,(x,y) in pos.items():
            if n[0]=='N':
                color='#2563EB' if n[1]=='0' else '#BE123C';label='GND' if n[1]=='0' else netnames[n[1]]
            else:
                c=graph.components[n[1]]
                color={'TL':'#172033','Port':'#159447'}.get(c.comp_type,'#D75B13')
                label=f'T{tlindex[n[1]]:02d}' if c.comp_type=='TL' else {'C_Block_In':'Cblk','C_Block':'Cblk','C_Bypass':'Cbyp','C_Bypass_Gate':'Cbyp','R_Stab':'R','C_Stab':'C','P_Source':'P1','P_Gate':'P2','P_Drain':'P1','P_RF_Out':'P2','P_VGS':'P3','P_VDD':'P3'}.get(n[1],n[1])
            ax.scatter(x,y,s=460 if n[0]=='C' else 340,color=color,zorder=3,edgecolors='white',linewidths=.7)
            ax.text(x,y,label,ha='center',va='center',color='white',fontsize=7,zorder=4)
            if n[0]=='C' and graph.components[n[1]].comp_type=='TL':
                c=graph.components[n[1]]; raw=next(a for a in comps if a.comp_id==n[1])
                ax.annotate(f"W={c.params['W']:.3f}\nL={raw.params['netlist_L']:.3f}",(x,y),xytext=(22,0) if abs(y)>1e-8 else (0,17),textcoords='offset points',ha='left' if abs(y)>1e-8 else 'center',va='center' if abs(y)>1e-8 else 'bottom',fontsize=6.5)
        ax.margins(.06,.10)
        ax.set_title(f"({'ab'[col]}) {'输入' if col==0 else '输出'}网络 · 无向二部图",loc='left',fontsize=13,weight='bold',pad=18)
        physical=renderer._analyze_topology(comps)
        physical['layout']=net
        physical['tags']={c.comp_id:f'T{tlindex[c.comp_id]:02d}' for c in comps if c.comp_type=='TL'}
        # Reuse the exact shared-copper renderer used by stage-one/two result figures.
        renderer._render_layout_view(axes[1,col],physical)
        axes[1,col].axis('off')
        for text in list(axes[1,col].texts):
            if text.get_text() != '开路':
                text.remove()
        ax=axes[1,col]
        # Enlarged display-only lumped components, grouped by their actual terminals.
        groups={}
        for item in net['lumped']:
            groups.setdefault(tuple(sorted(item['nodes'])),[]).append(item)
        for nodes,items in groups.items():
            if '0' in nodes:
                a=net['coords'][next(n for n in nodes if n!='0')]
                pad=min(net['ground_pads'],key=lambda p:(p['x']-a[0])**2+(p['y']-a[1])**2)
                b=(pad['x'],pad['y'])
            else:
                a,b=[net['coords'][n] for n in nodes]
            cx,cy=(a[0]+b[0])/2,(a[1]+b[1])/2
            vertical='0' in nodes
            for index,item in enumerate(items):
                offset=(index-(len(items)-1)/2)*.55
                px,py=cx+(offset if vertical else 0),cy+(0 if vertical else offset)
                w,h=(.8,1.2) if vertical else (abs(b[0]-a[0]),.38 if len(items)>1 else .8)
                color='#ECEFF6' if item['type']=='C' else '#4E5967'
                ax.add_patch(Rectangle((px-w/2,py-h/2),w,h,fc=color,
                                      ec='#586777',lw=1.2,zorder=12))
                if item['type']=='C':
                    for sign in (-1,1):
                        if vertical:
                            ax.plot([px-w/2,px+w/2],[py+sign*h*.29]*2,color='#9CA8B8',lw=2,zorder=13)
                        else:
                            ax.plot([px+sign*w*.29]*2,[py-h/2,py+h/2],color='#9CA8B8',lw=2,zorder=13)
                for point in (() if len(items)>1 else (a,b)):
                    end=(px,py+(-h/2 if point[1]<py else h/2)) if vertical else (px+(-w/2 if point[0]<px else w/2),py)
                    ax.plot([point[0],end[0]],[point[1],end[1]],color='#647285',lw=.8,zorder=11)
                if len(items)==1:
                    label=item['type']+' '+f"{item['value']:g} "+('pF' if item['type']=='C' else '\u03a9')
                    ax.annotate(label,(px,py),xytext=(14,0) if vertical else (0,19),
                        textcoords='offset points',ha='left' if vertical else 'center',va='center',
                        fontsize=8,color='#304C69',zorder=14)
            if len(items)>1:
                values={item['type']:item['value'] for item in items}
                label=f"RC: {values['R']:g} \u03a9 \u2225 {values['C']:g} pF"
                ax.annotate(label,(cx,cy),xytext=(30,28),textcoords='offset points',
                            ha='left',va='center',fontsize=8,color='#304C69',
                            arrowprops=dict(arrowstyle='-',color='#82919c',lw=.7),zorder=14)
        rfnode=port_net(graph,'source' if role=='in' else 'rf')
        port=next(p for p in net['ports'] if p['net']==rfnode)
        x,y=port['x'],port['y']
        direction=-1 if role=='in' else 1
        # Presentation-only connector outline; no addition to EM copper geometry.
        def connector_box(distance,length,height,color):
            a=x+direction*distance;b=x+direction*(distance+length)
            ax.add_patch(Rectangle((min(a,b),y-height/2),abs(b-a),height,
                fc=color,ec='#535B85',lw=1,zorder=9))
        connector_box(.25,1.5,1.0,'#D8DCCF')
        connector_box(1.75,2.2,4.2,'#C2C5D1')
        connector_box(3.95,1.1,2.7,'#B5B9C8')
        connector_box(5.05,3.1,3.1,'#D0D2DD')
        connector_box(8.15,.55,2.4,'#B8BECD')
        for dy in (-1.5,1.5):
            ax.add_patch(Circle((x+direction*2.6,y+dy),.42,fc='#F4F5F7',ec='#6A7086',lw=.8,zorder=10))
        ax.plot([x,x+direction*1.75],[y,y],color='#69715F',lw=2,zorder=10)
        ax.text(x+direction*5.3,y+2.8,'RF Connector',ha='center',fontsize=9,color='#36445D')
        # Label ports separately from component callouts.
        ax.annotate('RF Input' if role=='in' else 'RF Output',(x,y),
                    xytext=(0,-30),textcoords='offset points',ha='center',fontsize=8,color='#204b70')
        bp=next(p for p in net['ports'] if p['net']==port_net(graph,'bias'))
        # Same top-view DC module as the approved growth-region illustration.
        sx,sy=bp['x']-3.2,bp['y']+2.0
        ax.plot([bp['x']-.45,sx,sx],[bp['y']-.40,bp['y']-.40,sy],color='#526474',lw=1,zorder=9)
        draw_dc_connector(ax,sx,sy,scale=1.35)
        ax.text(sx+.47,sy+2.65,'VGS' if role=='in' else 'VDD',
                ha='center',fontsize=8,color='#304C69')
        # Leave Gate/Drain as device interfaces, not external RF connectors.
        devnode=port_net(graph,'gate' if role=='in' else 'drain')
        dp=next(p for p in net['ports'] if p['net']==devnode)
        ax.annotate('Gate' if role=='in' else 'Drain',(dp['x'],dp['y']),xytext=(20,-5) if role=='in' else (-15,-10),textcoords='offset points',ha='left' if role=='in' else 'right',fontsize=8,color='#204b70')
        pad_w,pad_h=1.8,2.0
        ax.add_patch(Rectangle((dp['x']-pad_w/2,dp['y']-pad_h/2),pad_w,pad_h,
                              fc='#D9B46C',ec='#765023',lw=1,zorder=8))
        lo,hi=ax.get_xlim();ax.set_xlim(min(lo,x-9.4),max(hi,x+9.4))
        axes[1,col].set_title(f"({'cd'[col]}) {'输入' if col==0 else '输出'}网络 · 最新共享几何版图",fontsize=13,pad=18)
        fig.text(.06+col*.49,.025,source.name+' | SHA-256 '+hashlib.sha256(source.read_bytes()).hexdigest()[:16],fontsize=9,color='#526474')
    fig.text(.5,.052,'连接器、放大器件及焊盘为非等比例接口示意，未纳入本次 EM 模型。',ha='center',fontsize=9,color='#526474')
    # Layout renderer adds a standalone legend at fixed figure coordinates; remove it here.
    for text in list(fig.texts):
        if text.get_position()==(.56,.052):text.remove()
    out=Path(__file__).resolve().parent
    for ext in ('png','pdf'):
        fig.savefig(out/f'Fig04_Matching_Networks_Topology_Layout.{ext}',dpi=260,facecolor='white',bbox_inches='tight',pad_inches=.02)
    plt.close(fig)
    print(out/'Fig04_Matching_Networks_Topology_Layout.png')


if __name__=='__main__':
    draw_chen_style_2x2()
