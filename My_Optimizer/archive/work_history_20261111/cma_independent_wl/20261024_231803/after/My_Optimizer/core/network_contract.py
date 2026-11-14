"""共享电路/接头契约：图、ADS 网表和最终板级几何使用同一组尺寸。"""
import math
import re
from pathlib import Path

import config
from circuit_graph import CircuitGraph, ComponentNode, NetNode


def port_net(graph, role):
    ids = {'drain': ('P_Drain', 'P1'), 'source': ('P_Source', 'P_Src', 'P1'),
           'gate': ('P_Gate', 'P2'), 'rf': ('P_RF_Out', 'P2'),
           'bias': ('P_VDD', 'P_VGS', 'P_Vgs', 'P3')}[role]
    for cid in ids:
        if cid in graph.comp_to_nets:
            return graph.comp_to_nets[cid][0]
    raise ValueError(f'找不到 {role} 端口')


def junctions(graph):
    result = []
    for node, cids in graph.net_to_comps.items():
        tls = [c for c in cids if graph.components[c].comp_type == 'TL']
        branches = [c for c in tls if any(k in c.lower() for k in ('bias', 'sis_root', 'stub', 'trap'))]
        if len(tls) < 2 or len(branches) != 1:
            continue
        branch = branches[0]
        main = [c for c in tls if c != branch]
        if len(main) not in (1, 2):
            raise ValueError(f'{node}: 三通主路数量异常')
        if len(main) == 1 and not any(graph.components[c].comp_type in ('Port','C','R') for c in cids):
            continue
        ws = [float(graph.components[c].params['W']) for c in main]
        if len(ws) == 1:
            ws.append(ws[0])
        result.append({'net': node, 'main': main, 'branch': branch,
                       'widths': ws + [float(graph.components[branch].params['W'])]})
    return result


def validate_junction_widths(widths):
    """MTEE_ADS 基础几何检查，宽主干直通三通由阶段四 HFSS 全波倒圆角精确建模。"""
    if len(widths) != 3 or not all(math.isfinite(w) and w >= config.TL_MIN_WIDTH_MM for w in widths):
        raise ValueError(f"MTEE_ADS 线宽异常: {widths}")


def prepare_junction_geometry(graph):
    """版本二十八：彻底废除短窄颈切片（jneck）和阶梯切片，直连三通，保持微带连续。"""
    return graph


def validate_graph_junctions(graph):
    for j in junctions(graph):
        validate_junction_widths(j['widths'])


def place_stub_on_uniform_trunk(graph):
    """版本二十八：支节直接挂接到主干三通上，不再生造 pre_tail 碎片。"""
    return graph


def graph_from_netlist(text, role='out'):
    """保留 R/C 和动态实例；MTEE 外边界还原为共享中心节点和中心间主路长度。"""
    graph = CircuitGraph('InputNetwork' if role == 'in' else 'OutputNetwork')
    parent, extra = {}, {}
    def find(n):
        parent.setdefault(n,n)
        if parent[n] != n:
            parent[n] = find(parent[n])
        return parent[n]
    tees = []
    for line in text.splitlines():
        if re.match(r'\s*MSTEP:',line):
            t=line.split()
            parent[find(t[2])] = find(t[1])
        if re.match(r'\s*MTEE(?:_ADS)?:',line):
            t=line.split(); widths=[float(re.search(rf'W{i}=([\d.eE+-]+)',line)[1]) for i in (1,2,3)]
            tees.append((t[1:4],widths))
            for n in t[2:4]: parent[find(n)] = find(t[1])
            for n in t[1:3]: extra[n]=widths[2]/2
    def add(cid,typ,nodes,params):
        graph.add_component(ComponentNode(cid,typ,params))
        for node in nodes:
            n=find(node)
            if n not in graph.nets: graph.add_net(NetNode(n,n=='0'))
            graph.connect(cid,n)
    for line in text.splitlines():
        t=line.split()
        if not t: continue
        if t[0].startswith('MLIN:'):
            w=float(re.search(r'W=([\d.eE+-]+)',line)[1]); l=float(re.search(r'L=([\d.eE+-]+)',line)[1])
            cid=t[0].split(':')[1]
            params={'W':w,'L':l+sum(extra.get(n,0) for n in t[1:3])}
            if 'junction_neck=1' in line: params['junction_neck']=True
            add(cid,'TL',t[1:3],params)
        elif t[0].startswith(('C:','R:')):
            typ=t[0][0]; value=float(re.search(rf'\b{typ}=([\d.eE+-]+)',line)[1])
            add(t[0].split(':')[1],typ,t[1:3],{typ:value})
        elif t[0].startswith('Port:'):
            m=re.search(r'Num=(\d+)',line)
            if not m: continue
            num=int(m[1]); ids=('P_Source','P_Gate','P_VGS') if role=='in' else ('P_Drain','P_RF_Out','P_VDD')
            if num <= 3: add(ids[num-1],'Port',[t[1]],{'Z0':50.0})
    return graph


def refresh_netlist_junctions(text, role):
    """CMA 改 MLIN 后重新编译三通；网表解析还原中心距，避免接头重复计长。"""
    from ads_translator import ADSNetlistTranslator
    # Update reference-plane offsets before parsing, so a changed branch W does
    # not silently subtract its width change from adjacent MLIN net lengths.
    widths = {}
    for line in text.splitlines():
        if line.lstrip().startswith('MLIN:'):
            fields=line.split();w=float(re.search(r'\bW=([\d.eE+-]+)',line)[1])
            for node in fields[1:3]: widths.setdefault(node,[]).append(w)
    def update_tee(match):
        line=match[0];nodes=line.split()[1:4]
        ws=[widths.get(n,[]) for n in nodes]
        for i in (0,1):
            if not ws[i]: ws[i]=ws[1-i]
        if any(len(w)!=1 for w in ws):
            raise ValueError(f'MTEE端口未唯一对应微带: {nodes}')
        for i,w in enumerate(ws,1):
            line=re.sub(rf'\bW{i}=[\d.eE+-]+',f'W{i}={w[0]:.6f}',line)
        return line
    text=re.sub(r'^\s*MTEE(?:_ADS)?:[^\r\n]+',update_tee,text,flags=re.M)
    graph=graph_from_netlist(text,role)
    validate_graph_junctions(graph)
    from board_geometry import validate_geometry
    validate_geometry(graph,role)
    return ADSNetlistTranslator().generate_sparam_netlist(graph)


def band_average(freqs, values):
    if len(freqs) != len(values) or len(freqs) < 2:
        raise ValueError('频带平均需要完整频点及数值')
    return sum((b-a)*(u+v)/2 for a,b,u,v in zip(freqs,freqs[1:],values,values[1:]))/(freqs[-1]-freqs[0])
