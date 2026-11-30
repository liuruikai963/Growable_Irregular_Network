# -*- coding: utf-8 -*-
"""
Circuit Schematic & Layout Renderer (最优电路原理图与物理版图一体化渲染器 - 通用拓扑版)
项目负责人: 柳锐凯
功能定位:
  1. 解析 CircuitGraph 内存对象或 ADS .net 网表文件;
  2. 采用纯图论 BFS 最短路径算法，自适应区分:
     - 漏极输出三端口网络 (Drain–RF–VDD 匹配网络, 3 Ports: P1 Drain, P2 RF Out, P3 VDD)
     - 源–栅输入二端口网络 (Source–Gate 匹配网络, 2 Ports: P1 Source, P2 Gate + VGS 偏置支节)
     - 初始极简单主干骨架 (1 根微带未生长种子)
  3. 双视角一体化渲染 (300 DPI 出版级):
     - View (a): 原理图符号拓扑图 (Schematic View, ADS 工业规范与高对比度微波符号)
     - View (b): 物理几何版图俯视图 (Physical Layout View, 真实微带几何比例与铜箔形态)
"""

import os
import re
import sys
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
import hashlib
import json
import uuid

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# 配置中文与英文字体
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


class CircuitComponentData:
    """元器件数据抽象"""
    def __init__(self, comp_id: str, comp_type: str, params: Dict[str, float], nets: List[str]):
        self.comp_id = comp_id
        self.comp_type = comp_type  # 'TL', 'C', 'Port'
        self.params = params
        self.nets = nets


class CircuitSchematicRenderer:
    """
    微波电路原理图与物理版图一体化通用渲染引擎
    """
    def __init__(self, dpi: int = 300):
        self.dpi = dpi

    @staticmethod
    def parse_netlist_file(netlist_path: str) -> Tuple[List[CircuitComponentData], str]:
        """从 .net 网表文件解析元器件与网络连接"""
        if not os.path.exists(netlist_path):
            raise FileNotFoundError(f"网表文件不存在: {netlist_path}")

        # 与 ADS/HFSS 共用接头节点归并和 MLIN 中心距定义。
        core = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'core')
        if core not in sys.path: sys.path.insert(0,core)
        from network_contract import graph_from_netlist
        with open(netlist_path, 'r', encoding='utf-8') as handle:
            text = handle.read()
        # 工况注释也含 VGS，不能据此把漏极输出网判成栅极输入网。
        elements='\n'.join(line.split(';',1)[0] for line in text.splitlines()
            if re.match(r'\s*(?:MLIN|C|R|Port):',line))
        role = 'in' if re.search(r'(?:r_stab|c_stab|c_block_in|src_rf|vgs)',elements,re.IGNORECASE) else 'out'
        graph = graph_from_netlist(text,role)
        raw_lengths = {m[1]:float(m[2]) for m in re.finditer(r'^MLIN:(\S+).*?\bL=([\d.eE+-]+)',text,re.MULTILINE)}
        components = []
        port_ids = ('P_Source','P_Gate','P_VGS') if role == 'in' else ('P_Drain','P_RF_Out','P_VDD')
        for cid,comp in graph.components.items():
            params = dict(comp.params)
            if comp.comp_type == 'TL': params['netlist_L'] = raw_lengths[cid]
            if comp.comp_type == 'Port': params['Num'] = port_ids.index(cid)+1
            components.append(CircuitComponentData(cid,comp.comp_type,params,list(graph.comp_to_nets[cid])))
        name = re.search(r'CircuitGraph:\s*(.*)',text)
        components.extend(CircuitSchematicRenderer._parse_tees(text))
        return components, name[1].strip() if name else 'Evolved_Network'

    @staticmethod
    def _parse_tees(text):
        # 三通在图分析中归并节点，但显示信息必须保留原网表实例和端口顺序。
        components = []
        for m in re.finditer(r'^\s*(MTEE(?:_ADS)?|MSCROSS):(\S+)\s+([^\r\n]*)', text, re.M):
            count = 4 if m[1] == 'MSCROSS' else 3
            ports = m[3].split()[:count]
            params = {f'W{i}': float(re.search(rf'\bW{i}=([\d.eE+-]+)', m[3])[1]) for i in range(1, count+1)}
            params['model'] = m[1]
            params['ports'] = ports
            params['attached'] = [next((line.split()[0].split(':')[1] for line in text.splitlines()
                if line.startswith('MLIN:') and n in line.split()[1:3]), None) for n in params['ports']]
            components.append(CircuitComponentData(m[2], 'MTEE', params, [ports[0]]))
        return components

    @staticmethod
    def extract_from_graph(graph) -> Tuple[List[CircuitComponentData], str]:
        """从 CircuitGraph 内存对象直接提取组件数据"""
        components: List[CircuitComponentData] = []
        circuit_name = getattr(graph, 'graph_id', 'Evolved_Circuit')

        from ads_translator import ADSNetlistTranslator
        elements = ADSNetlistTranslator().generate_elements(graph)
        raw_lengths = {m[1]:float(m[2]) for m in re.finditer(r'^MLIN:(\S+).*?\bL=([\d.eE+-]+)',elements,re.MULTILINE)}
        for c_id, comp in graph.components.items():
            nets = ['0' if graph.nets[n].is_ground else n for n in graph.comp_to_nets.get(c_id, [])]
            c_type = comp.comp_type
            params = dict(comp.params) if comp.params else {}
            if c_type == 'TL': params['netlist_L'] = raw_lengths[c_id]
            if c_type == 'Port':
                for num,ids in enumerate((('P_Drain','P_Source','P_Src','P1'),('P_RF_Out','P_Gate','P2'),('P_VDD','P_VGS','P_Vgs','P3')),1):
                    if c_id in ids: params['Num']=num
            components.append(CircuitComponentData(c_id, c_type, params, nets))

        for tee in CircuitSchematicRenderer._parse_tees(elements):
            from network_contract import junctions
            index=re.fullmatch(r'(?:Tee|Cross)_(\d+)',tee.comp_id)
            refs=junctions(graph)
            if not index or int(index[1])>=len(refs):
                raise ValueError(f'{tee.comp_id}: 无法唯一映射三通节点')
            tee.nets = [refs[int(index[1])]['net']]
            components.append(tee)
        return components, circuit_name

    @staticmethod
    def _find_bfs_path(adj: Dict[str, List[Tuple[str, CircuitComponentData]]], start: str, target: str) -> Optional[List[Tuple[str, Optional[CircuitComponentData]]]]:
        """纯图论 BFS 最短路径搜索"""
        queue = [[(start, None)]]
        visited = {start}
        while queue:
            path = queue.pop(0)
            curr = path[-1][0]
            if curr == target:
                return path
            for nxt, comp in adj.get(curr, []):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(path + [(nxt, comp)])
        return None

    def _analyze_topology(self, components: List[CircuitComponentData]) -> Dict[str, Any]:
        """
        基于图论拓扑搜索，精准解析：
        1. 主射频通路 (Main RF Path: P1 -> P2 上的串联微带与电容)
        2. 偏置通路 (Bias Path: P1 -> P3 (输出) 或 Tee -> P3 (输入))
        3. 稳定网络 (Stabilization Network: 栅端并联 R_Stab // C_Stab)
        4. 支节挂载 (Stubs: 挂载在主干节点还是偏置通路节点，是否为对称双支节)
        """
        ports = {}
        for c in components:
            if c.comp_type == 'Port':
                num = c.params.get('Num', None)
                if num is None:
                    cid = c.comp_id.upper()
                    if 'DRAIN' in cid or 'IN' in cid or 'P1' in cid:
                        num = 1
                    elif 'RF' in cid or 'OUT' in cid or 'P2' in cid:
                        num = 2
                    elif 'VDD' in cid or 'VGS' in cid or 'P3' in cid:
                        num = 3
                    else:
                        num = len(ports) + 1
                ports[f"P{num}"] = (c.nets[0], c.params.get('Z0', 50.0))

        p1_node = ports.get('P1', ('N_P1', 50.0))[0]
        p2_node = ports.get('P2', ('N_P2', 50.0))[0]
        p3_node = ports.get('P3', (None, 50.0))[0]
        p1_z0 = ports.get('P1', ('N_P1', 50.0))[1]
        p2_z0 = ports.get('P2', ('N_P2', 50.0))[1]

        has_p3 = (p3_node is not None) or any('vdd' in n.lower() or 'vgs' in n.lower() or 'p3' in n.lower() for c in components for n in c.nets)
        if has_p3 and not p3_node:
            p3_node = 'N_P3'

        # 判断网络角色: 'input' vs 'output'
        all_nets_str = " ".join(" ".join(c.nets) for c in components).lower()
        all_ids_str = " ".join(c.comp_id for c in components).lower()
        if any(k in all_nets_str or k in all_ids_str for k in ['vgs', 'gate', 'src_rf', 'step_in', 'stab', 'r_stab', 'c_stab']):
            is_input = True
        elif p1_z0 >= 45.0 and p2_z0 < 25.0:  # 50Ω源 -> ~3Ω栅
            is_input = True
        elif p1_z0 < 25.0 and p2_z0 >= 45.0:  # ~15Ω漏 -> 50Ω负载
            is_input = False
        else:
            is_input = False

        is_output = not is_input
        is_3port = (p3_node is not None) or has_p3

        # 构建邻接表 (忽略直流地 0，防止路径通过地线短路)
        adj: Dict[str, List[Tuple[str, CircuitComponentData]]] = {}
        for c in components:
            if c.comp_type in ('Port', 'MTEE'):
                continue
            n1, n2 = c.nets[0], c.nets[1]
            if n1 != '0' and n2 != '0':
                adj.setdefault(n1, []).append((n2, c))
                adj.setdefault(n2, []).append((n1, c))

        # 1. 提取主通路 (P1 -> P2)
        main_path = self._find_bfs_path(adj, p1_node, p2_node)
        main_comps = [step[1] for step in main_path[1:]] if main_path else []
        main_nodes = [step[0] for step in main_path] if main_path else [p1_node, p2_node]

        # 2. 提取偏置通路
        bias_comps = []
        bias_nodes = []
        if is_3port and p3_node:
            bias_path = self._find_bfs_path(adj, p1_node, p3_node)
            if bias_path:
                bias_comps = [step[1] for step in bias_path[1:] if step[1] not in main_comps]
                bias_nodes = [step[0] for step in bias_path]
        else:
            for c in components:
                if c.comp_type == 'TL' and ('bias' in c.comp_id.lower() or '0' in c.nets):
                    bias_comps.append(c)

        accounted = set(main_comps) | set(bias_comps)
        stubs = []
        r_stab = None
        c_stab = None
        c_block = None
        c_bypass = None

        for c in components:
            if c.comp_type == 'Port':
                continue
            cid_l = c.comp_id.lower()
            if c.comp_type == 'R':
                r_stab = c
            elif c.comp_type == 'C':
                if 'stab' in cid_l:
                    c_stab = c
                elif 'bypass' in cid_l or '0' in c.nets or (p3_node and p3_node in c.nets and 'block' not in cid_l):
                    c_bypass = c
                elif 'block' in cid_l:
                    c_block = c
                elif c in main_comps:
                    c_block = c
                else:
                    c_block = c
            elif c.comp_type == 'TL':
                if c not in accounted:
                    stubs.append(c)

        # 3. 支节挂载节点归属 (支持单支节与多段级联支节，如 SIS: [TL_sis_root, TL_sis_pad])
        # 数据结构: main_stubs[main_node] = List[List[CircuitComponentData]] (每个挂载点可挂一个或多个级联链)
        main_stubs: Dict[str, List[List[CircuitComponentData]]] = {node: [] for node in main_nodes}
        bias_stubs: Dict[str, List[List[CircuitComponentData]]] = {node: [] for node in bias_nodes}
        unassigned_stubs = []

        # 构建支节内部邻接关系，以提取级联支节链
        stub_adj: Dict[str, List[Tuple[str, CircuitComponentData]]] = {}
        for st in stubs:
            n1, n2 = st.nets[0], st.nets[1]
            stub_adj.setdefault(n1, []).append((n2, st))
            stub_adj.setdefault(n2, []).append((n1, st))

        # 针对每个主干节点，BFS 搜索从该节点延伸出去的所有支节链
        visited_stubs = set()
        for m_node in main_nodes:
            for next_node, st in stub_adj.get(m_node, []):
                if st in visited_stubs:
                    continue
                # 追踪一条完整的级联支节链
                chain = [st]
                visited_stubs.add(st)
                curr_n = next_node
                while True:
                    next_steps = [s for s in stub_adj.get(curr_n, []) if s[1] not in visited_stubs and s[0] not in main_nodes]
                    if not next_steps:
                        break
                    nxt_n, nxt_st = next_steps[0]
                    chain.append(nxt_st)
                    visited_stubs.add(nxt_st)
                    curr_n = nxt_n
                main_stubs[m_node].append(chain)

        # 针对每个偏置节点，搜索偏置支节链 (如偏置陷阱)
        for b_node in bias_nodes:
            for next_node, st in stub_adj.get(b_node, []):
                if st in visited_stubs:
                    continue
                chain = [st]
                visited_stubs.add(st)
                curr_n = next_node
                while True:
                    next_steps = [s for s in stub_adj.get(curr_n, []) if s[1] not in visited_stubs and s[0] not in bias_nodes]
                    if not next_steps:
                        break
                    nxt_n, nxt_st = next_steps[0]
                    chain.append(nxt_st)
                    visited_stubs.add(nxt_st)
                    curr_n = nxt_n
                bias_stubs[b_node].append(chain)

        unassigned_stubs = [st for st in stubs if st not in visited_stubs]

        main_tls = [c for c in main_comps if c.comp_type == 'TL']
        bias_tls = [c for c in bias_comps if c.comp_type == 'TL']

        return {
            'is_3port': is_3port,
            'is_input': is_input,
            'is_output': is_output,
            'p1_node': p1_node,
            'p2_node': p2_node,
            'p3_node': p3_node,
            'main_tls': main_tls,
            'main_comps': main_comps,
            'main_nodes': main_nodes,
            'bias_tls': bias_tls,
            'bias_nodes': bias_nodes,
            'c_block': c_block,
            'c_bypass': c_bypass,
            'r_stab': r_stab,
            'c_stab': c_stab,
            'main_stubs': main_stubs,
            'bias_stubs': bias_stubs,
            'unassigned_stubs': unassigned_stubs
            ,'tees': [c for c in components if c.comp_type == 'MTEE']
        }

    def render(
        self,
        components: List[CircuitComponentData],
        save_path: str,
        circuit_name: str = "Proposed_Dual_Fidelity_Network",
        generation_info: str = "最新世代最优收敛个体",
        source_path: Optional[str] = None
    ) -> str:
        """
        核心渲染主函数: 绘制原理图 + 物理版图双视角一体化面板
        """
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        topo = self._analyze_topology(components)
        is_output = topo['is_output']
        from circuit_graph import CircuitGraph, ComponentNode, NetNode
        from board_geometry import network_layout
        graph=CircuitGraph(circuit_name)
        for c in components:
            if c.comp_type == 'MTEE':
                continue
            graph.add_component(ComponentNode(c.comp_id,c.comp_type,dict(c.params)))
            for node in c.nets:
                if node not in graph.nets: graph.add_net(NetNode(node,node=='0'))
                graph.connect(c.comp_id,node)
        topo['layout']=network_layout(graph,'out' if is_output else 'in')
        tls=[c for c in components if c.comp_type=='TL']
        topo['tags']={c.comp_id:f'T{i+1:02d}' for i,c in enumerate(tls)}
        # 主干沿 P1→P2 编号；输入支路反向编号，使靠 Gate 的支路为 Wsi1。
        suffix='i' if topo['is_input'] else 'o'
        main=[c for c in topo['main_tls'] if not c.params.get('interface_role')]
        branch=[c for node in topo['main_nodes'] for chain in topo['main_stubs'].get(node,[]) for c in chain
                if c.comp_type=='TL' and not c.params.get('interface_role')]
        if topo['is_input']: branch.reverse()
        bias=[c for c in topo['bias_tls'] if not c.params.get('interface_role')]
        groups=[(main, suffix), (branch, 's'+suffix), (bias, 'p'+suffix),
                ([c for c in tls if c.params.get('interface_role')], 'f'+suffix)]
        variables={}
        for group, prefix in groups:
            for i,c in enumerate(group,1):
                tail='' if prefix.startswith('p') and i==1 else str(i)
                variables[c.comp_id]=(f'W{prefix}{tail}',f'L{prefix}{tail}')
        for c in tls:
            if c.comp_id not in variables:
                variables[c.comp_id]=(f'W_{c.comp_id}',f'L_{c.comp_id}')
        topo['variables']=variables
        digest=hashlib.sha256(Path(source_path).read_bytes()).hexdigest() if source_path else ''

        fig = plt.figure(figsize=(22, 12.5), dpi=self.dpi)
        fig.patch.set_facecolor('#F8F9FA')

        # 顶部全局标题栏
        if is_output:
            main_title = "Drain–RF–VDD 输出网络 · 网表连接与共享几何模型"
        else:
            main_title = "Source–Gate–VGS 输入网络 · 网表连接与共享几何模型"

        fig.text(0.5, 0.965, main_title, ha='center', va='top', fontsize=16, fontweight='bold', color='#1A237E')
        sub_title=f'来源：{Path(source_path).name}  |  SHA-256: {digest[:16]}' if source_path else f'来源：CircuitGraph {circuit_name}'
        fig.text(0.5, 0.932, sub_title, ha='center', va='top', fontsize=10.5, color='#455A64')
        fig.text(0.5, 0.908, generation_info, ha='center', va='top', fontsize=10, color='#9b3628')

        # 划分子图: 左侧为原理图 (Schematic View), 右侧为物理版图 (Physical Layout View)
        ax_sch = fig.add_axes([0.04, 0.17, 0.48, 0.70])
        ax_lay = fig.add_axes([0.56, 0.25, 0.40, 0.63])

        # 1. 渲染原理图视角
        self._render_schematic_view(ax_sch, topo)

        # 2. 渲染物理版图视角
        self._render_layout_view(ax_lay, topo)

        detail=fig.add_axes([.56,.075,.41,.14]);detail.axis('off')
        rows=[[topo['tags'][c.comp_id],c.comp_id+(' · 固定' if c.params.get('interface_role') else ''),f"{variables[c.comp_id][0]}={c.params['W']:.6f}",f"{variables[c.comp_id][1]}={c.params.get('netlist_L',c.params['L']):.6f}"] for c in tls]
        table=detail.table(cellText=rows,colLabels=['编号','MLIN 实例','W 变量 / mm','L 变量 / mm'],cellLoc='left',colLoc='left',bbox=[0,0,1,1],colWidths=[.08,.32,.30,.30])
        table.auto_set_font_size(False);table.set_fontsize(8.5)
        for (r,c),cell in table.get_celld().items():
            cell.set_edgecolor('#dce3e9');cell.set_linewidth(.5);cell.set_facecolor('#edf2f6' if r==0 else 'white')
        fig.text(.56,.225,'尺寸来自原始 MLIN；接头中心距不冒作 MLIN 净长。',fontsize=9,color='#526474')
        fig.text(.04,.036,'铜色：共享模型铜箔（含接头）；蓝虚线：ADS 集总器件连接。临时焊盘，非加工定稿。',fontsize=9,color='#526474')
        fig.text(.04,.012,'原理图不按比例；C/R 为理想集总模型；几何一致性不替代接头电磁有效性验收。',fontsize=9,color='#697986')
        plt.savefig(save_path, dpi=self.dpi, facecolor=fig.get_facecolor(), edgecolor='none', bbox_inches='tight',metadata={'Source':str(Path(source_path).resolve()) if source_path else circuit_name,'SourceSHA256':digest})
        plt.close(fig)
        return save_path

    def render_from_file(self, netlist_path: str, save_path: str, generation_info: Optional[str] = None) -> str:
        """从网表文件一键渲染"""
        comps, name = self.parse_netlist_file(netlist_path)
        if generation_info is None:
            if "best_3port" in netlist_path or "output" in netlist_path:
                generation_info = "输出网络候选（性能状态未提供）"
            elif "best_input" in netlist_path or "input" in netlist_path:
                generation_info = "输入网络候选（性能状态未提供）"
            elif "skeleton" in netlist_path:
                generation_info = "演化初始极简单主干骨架种子 (Initial Minimal Single-Line Skeleton)"
            else:
                generation_info = "最新演化电路"
        return self.render(comps, save_path, circuit_name=name, generation_info=generation_info, source_path=netlist_path)

    def render_from_graph(self, graph, save_path: str, generation_info: Optional[str] = None) -> str:
        """从 CircuitGraph 内存对象一键渲染"""
        comps, name = self.extract_from_graph(graph)
        info = generation_info if generation_info else "内存 CircuitGraph 拓扑图"
        return self.render(comps, save_path, circuit_name=name, generation_info=info)

    # =========================================================================
    # 视角 A: 原理图符号视角 (自适应 3 端口输出 vs 2 端口输入)
    # =========================================================================
    def _render_schematic_view(self, ax: plt.Axes, topo: Dict[str, Any]):
        ax.set_facecolor('#FFFFFF')
        ax.axis('off')

        if topo.get('main_comps'):
            self._render_tee_schematic(ax, topo)
            return
        if topo.get('is_input', False):
            self._render_input_schematic_view(ax, topo)
            return

        is_output = topo.get('is_output', True)
        main_tls = topo['main_tls']
        main_nodes = topo['main_nodes']
        bias_tls = topo['bias_tls']
        bias_nodes = topo['bias_nodes']
        c_block = topo['c_block']
        c_bypass = topo['c_bypass']
        main_stubs = topo['main_stubs']
        bias_stubs = topo['bias_stubs']

        # 浅色边框与标题
        rect_border = patches.FancyBboxPatch((-1.0, -3.8), 18.0, 15.2, boxstyle="round,pad=0.2",
                                             ec='#CFD8DC', fc='#FFFFFF', lw=1.2)
        ax.add_patch(rect_border)
        ax.text(-0.5, 11.0, "View (a) 电路原理图符号拓扑 (Schematic View, ADS 工业规范)",
                fontsize=11.5, fontweight='bold', color='#263238', ha='left', va='top')

        p1_x, p1_y = 0.2, 3.2
        feed_x = 1.8

        # --- Port 1 ---
        p1_label = "Port 1\nDrain (管芯漏极)\nCGH40010F Z_opt" if is_output else "Port 1\nSource (50Ω 射频源)\nRF Input"
        p1_col = '#1976D2' if is_output else '#0288D1'
        ax.plot([p1_x, feed_x], [p1_y, p1_y], color='#37474F', lw=2.0)
        self._draw_port_symbol(ax, p1_x, p1_y, "Port 1", p1_label, p1_col, 'left')
        ax.plot(feed_x, 3.2, 'o', color='#263238', markersize=5, zorder=5)

        # --- 沿主干排列微带线 ---
        n_main = max(1, len(main_tls))
        main_span = 8.5
        seg_len = main_span / n_main
        curr_x = feed_x
        node_coords = {main_nodes[0]: curr_x}

        for idx, tl in enumerate(main_tls):
            next_x = curr_x + seg_len
            cx = (curr_x + next_x) / 2.0
            w = tl.params.get('W', 1.6)
            l = tl.params.get('netlist_L', tl.params.get('L', 3.0))

            # 绘制 MLIN 方框
            b_w = seg_len * 0.72
            b_h = 0.85
            ax.add_patch(patches.Rectangle((cx - b_w/2, 3.2 - b_h/2), b_w, b_h, fc='#FFF9C4', ec='#F57F17', lw=1.4, zorder=4))
            ax.plot([curr_x, cx - b_w/2], [3.2, 3.2], color='#37474F', lw=2.0)
            ax.plot([cx + b_w/2, next_x], [3.2, 3.2], color='#37474F', lw=2.0)
            ax.plot(next_x, 3.2, 'o', color='#263238', markersize=4, zorder=5)

            # 标注 W 与 L (统一置于上方，防止与下方挂载的谐波支节产生任何重叠)
            lbl_y = 3.2 + b_h/2 + 0.15
            va = 'bottom'
            ax.text(cx, lbl_y, f"{tl.comp_id}\nW={w:.2f}\nL={l:.2f}", ha='center', va=va, fontsize=6.8, fontweight='bold', color='#0277BD')

            curr_x = next_x
            if idx + 1 < len(main_nodes):
                node_coords[main_nodes[idx + 1]] = curr_x

        # --- C_Block (若有) 与 Port 2 ---
        if c_block:
            c_val = c_block.params.get('C', 15.0)
            cb_cx = curr_x + 1.2
            p2_x = cb_cx + 1.6
            c_gap = 0.25
            ax.plot([curr_x, cb_cx - c_gap/2], [3.2, 3.2], color='#37474F', lw=2.0)
            self._draw_capacitor_symbol(ax, cb_cx, 3.2, c_block.comp_id, c_val, orientation='horizontal')
            ax.plot([cb_cx + c_gap/2, p2_x - 0.35], [3.2, 3.2], color='#37474F', lw=2.0)
        else:
            p2_x = curr_x + 1.6
            ax.plot([curr_x, p2_x - 0.35], [3.2, 3.2], color='#37474F', lw=2.0)

        p2_label = "Port 2\nRF Output (50Ω 负载)\nZ_load=50Ω" if is_output else "Port 2\nGate (CGH40010F 栅极)\n器件模型接口"
        p2_col = '#388E3C' if is_output else '#E65100'
        self._draw_port_symbol(ax, p2_x, 3.2, "Port 2", p2_label, p2_col, 'right')

        # --- 主干支节 (Stubs on Main Path, 支持单节及多段级联支节如 SIS) ---
        for node, chain_list in main_stubs.items():
            if not chain_list:
                continue
            jx = node_coords.get(node, feed_x + 2.0)
            for c_idx, chain in enumerate(chain_list):
                if not chain:
                    continue
                # 确定该链的走向: top vs bot
                first_st = chain[0]
                is_top = 'top' in first_st.comp_id.lower() or (c_idx == 0 and len(chain_list) > 1) or (c_idx % 2 == 1 and 'bot' not in first_st.comp_id.lower())
                if 'bot' in first_st.comp_id.lower() or 'sis' in first_st.comp_id.lower():
                    is_top = False

                box_w = 0.65
                seg_step = 1.6
                cur_stub_y = 3.2

                # 逐段延伸绘制级联支节
                for s_i, st in enumerate(chain):
                    st_w = st.params.get('W', 1.0)
                    st_l = st.params.get('netlist_L', st.params.get('L', 4.0))
                    box_h = 1.15
                    if is_top:
                        nxt_y = cur_stub_y + seg_step
                        cy = (cur_stub_y + nxt_y) / 2.0
                        ax.plot([jx, jx], [cur_stub_y, cy - box_h/2], color='#37474F', lw=2.0)
                        ax.add_patch(patches.Rectangle((jx - box_w/2, cy - box_h/2), box_w, box_h, fc='#FFF3E0', ec='#E65100', lw=1.2, zorder=4))
                        ax.text(jx + box_w/2 + 0.15, cy, f"{st.comp_id}\nW={st_w:.2f}\nL={st_l:.2f}", ha='left', va='center', fontsize=6.2, fontweight='bold', color='#E65100')
                        ax.plot([jx, jx], [cy + box_h/2, nxt_y], color='#37474F', lw=2.0)
                        cur_stub_y = nxt_y
                    else:
                        nxt_y = cur_stub_y - seg_step
                        cy = (cur_stub_y + nxt_y) / 2.0
                        ax.plot([jx, jx], [cur_stub_y, cy + box_h/2], color='#37474F', lw=2.0)
                        ax.add_patch(patches.Rectangle((jx - box_w/2, cy - box_h/2), box_w, box_h, fc='#FFF3E0', ec='#E65100', lw=1.2, zorder=4))
                        ax.text(jx + box_w/2 + 0.15, cy, f"{st.comp_id}\nW={st_w:.2f}\nL={st_l:.2f}", ha='left', va='center', fontsize=6.2, fontweight='bold', color='#E65100')
                        ax.plot([jx, jx], [cy - box_h/2, nxt_y], color='#37474F', lw=2.0)
                        cur_stub_y = nxt_y

                # 末端开路符号
                if is_top:
                    ax.plot(jx, cur_stub_y + 0.2, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5)
                    ax.text(jx, cur_stub_y + 0.45, "开路(Top)", ha='center', va='bottom', fontsize=7.0, color='#D32F2F')
                else:
                    ax.plot(jx, cur_stub_y - 0.2, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5)
                    ax.text(jx, cur_stub_y - 0.45, "开路(Bot)", ha='center', va='top', fontsize=7.0, color='#D32F2F')

        # --- 偏置支路 (Bias Path) ---
        if is_output and bias_tls:
            # 输出三端口：从 feed_x (Drain 节点) 向上垂直引出多节阶梯偏置线
            n_bias = len(bias_tls)
            b_step_h = 3.6 / max(1, n_bias)
            by = 3.2
            bias_node_coords = {bias_nodes[0]: by} if bias_nodes else {}

            for b_idx, b_tl in enumerate(bias_tls):
                nxt_by = by + b_step_h
                b_cy = (by + nxt_by) / 2.0
                bw = b_tl.params.get('W', 1.0)
                bl = b_tl.params.get('netlist_L', b_tl.params.get('L', 4.0))
                box_h = b_step_h * 0.72
                ax.add_patch(patches.Rectangle((feed_x - 0.38, b_cy - box_h/2), 0.76, box_h, fc='#EFEBE9', ec='#6D4C41', lw=1.2, zorder=4))
                ax.plot([feed_x, feed_x], [by, b_cy - box_h/2], color='#37474F', lw=2.0)
                ax.plot([feed_x, feed_x], [b_cy + box_h/2, nxt_by], color='#37474F', lw=2.0)
                ax.plot(feed_x, nxt_by, 'o', color='#263238', markersize=4, zorder=5)
                ax.text(feed_x - 0.5, b_cy, f"{b_tl.comp_id}\nW={bw:.2f}\nL={bl:.2f}", ha='right', va='center', fontsize=6.8, fontweight='bold', color='#4E342E')
                by = nxt_by
                if b_idx + 1 < len(bias_nodes):
                    bias_node_coords[bias_nodes[b_idx + 1]] = by

            # 偏置支路上的谐波陷阱 (如 TL_trap_8 挂在 net_N_step_6)
            for b_node, b_stubs in bias_stubs.items():
                if not b_stubs:
                    continue
                trap_y = bias_node_coords.get(b_node, by - b_step_h)
                for tr in b_stubs:
                    tr_w = tr.params.get('W', 0.8)
                    tr_l = tr.params.get('netlist_L', tr.params.get('L', 4.5))
                    tr_cx = feed_x + 1.6
                    ax.plot([feed_x, tr_cx - 0.7], [trap_y, trap_y], color='#37474F', lw=2.0)
                    ax.add_patch(patches.Rectangle((tr_cx - 0.7, trap_y - 0.35), 1.4, 0.7, fc='#FFF3E0', ec='#E65100', lw=1.2, zorder=4))
                    ax.text(tr_cx, trap_y, f"{tr.comp_id}\nW={tr_w:.2f}, L={tr_l:.2f}", ha='center', va='center', fontsize=6.5, fontweight='bold', color='#E65100')
                    ax.plot([tr_cx + 0.7, tr_cx + 1.2], [trap_y, trap_y], color='#37474F', lw=2.0)
                    ax.plot(tr_cx + 1.2, trap_y, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5)
                    ax.text(tr_cx + 1.35, trap_y, "开路陷阱\n(Bias Trap)", ha='left', va='center', fontsize=7.0, color='#D32F2F')

            # 偏置顶端汇聚点 -> Port 3 (VDD)
            p3_y = by + 1.2
            ax.plot([feed_x, feed_x], [by, p3_y - 0.35], color='#37474F', lw=2.0)
            self._draw_port_symbol(ax, feed_x, p3_y, "Port 3", "Port 3\nVDD 直流偏置接口", '#C2185B', 'top')

            # C_Bypass 旁路去耦电容向右引出
            byp_x = feed_x + 1.8
            c_byp_val = c_bypass.params.get('C', 15.0) if c_bypass else 15.0
            ax.plot([feed_x, byp_x], [by + 0.2, by + 0.2], color='#37474F', lw=2.0)
            ax.plot([byp_x, byp_x], [by + 0.2, by - 0.3], color='#37474F', lw=2.0)
            self._draw_capacitor_symbol(ax, byp_x, by - 0.45, "C_Bypass", c_byp_val, orientation='vertical')
            gnd_y = by - 1.2
            ax.plot([byp_x, byp_x], [by - 0.6, gnd_y], color='#37474F', lw=2.0)
            self._draw_ground_symbol(ax, byp_x, gnd_y)

        elif not is_output and bias_tls:
            # 输入二端口：从 Gate 节点向上垂直引出 λ/4 栅偏置线
            b_tl = bias_tls[0]
            bw = b_tl.params.get('W', 0.56)
            bl = b_tl.params.get('netlist_L', b_tl.params.get('L', 17.9))
            bias_x = curr_x
            ax.plot([bias_x, bias_x], [3.2, 5.0], color='#37474F', lw=2.0)
            ax.add_patch(patches.Rectangle((bias_x - 0.38, 5.0), 0.76, 1.8, fc='#EFEBE9', ec='#6D4C41', lw=1.2, zorder=4))
            ax.text(bias_x + 0.5, 5.9, f"{b_tl.comp_id} (λ/4 高阻线)\nW={bw:.2f}\nL={bl:.2f}", ha='left', va='center', fontsize=7.2, fontweight='bold', color='#4E342E')
            ax.plot([bias_x, bias_x], [6.8, 7.8], color='#37474F', lw=2.0)
            # VGS 栅极直流馈电符
            self._draw_port_symbol(ax, bias_x, 8.2, "VGS", "VGS 栅极偏置接口", '#8E24AA', 'top')

        # 左下角 MSUB 基板卡
        self._draw_msub_box(ax, -0.6, -3.2)
        self._draw_tees(ax, topo, node_coords)
        ax.set_xlim(-1.2, 17.5)
        ax.set_ylim(-3.8, 11.5)



    # =========================================================================
    # 视角 B: 物理版图几何视角 (真实微带尺度与铜箔阶梯布局)
    # =========================================================================
    def _render_layout_view(self, ax, topo):
        """Display the shared copper polygons, including junctions and holes."""
        from board_geometry import draw_copper_polygons
        from network_contract import port_net
        from shapely.geometry import box
        from shapely.ops import unary_union
        net=topo['layout'];graph=net['graph'];coords=net['coords'];tags=topo['tags']
        draw_copper_polygons(ax,net['polygons'],fc='#d89a47',ec='#765023',lw=1,zorder=2)
        for p in net['ground_pads']:
            draw_copper_polygons(ax,[box(p['x']-p['width']/2,p['y']-p['length']/2,p['x']+p['width']/2,p['y']+p['length']/2)],fc='#d89a47',ec='#765023',lw=1,zorder=2)
            ax.annotate('GND',(p['x'],p['y']),xytext=(18,12),textcoords='offset points',fontsize=8,color='#176ca4')
        x0,y0,x1,y1=unary_union(net['polygons']).bounds;width=max(x1-x0,6);height=max(y1-y0,6)
        for main in (True,False):
            labels=sorted([l for l in net['labels'] if (abs(l['y'])<1e-9)==main],key=lambda l:(l['x'],l['y']))
            for i,l in enumerate(labels):
                x=x0+width*(i+1)/(len(labels)+1);y=y0-height*.09 if main else y1+height*(.045+.05*(i%2))
                ax.annotate(tags[l['name']],(l['x'],l['y']),xytext=(x,y),ha='center',fontsize=9,color='#354a59',bbox=dict(fc='white',ec='#dce3e9',pad=1.5),arrowprops=dict(arrowstyle='-',color='#82919c',lw=.7),zorder=7)
        groups={}
        for item in net['lumped']: groups.setdefault(tuple(sorted(item['nodes'])),[]).append(item)
        device_legend=[]
        for index,(nodes,items) in enumerate(groups.items(),1):
            if '0' in nodes:
                a=coords[next(n for n in nodes if n!='0')];pad=min(net['ground_pads'],key=lambda p:(p['x']-a[0])**2+(p['y']-a[1])**2);b=(pad['x'],pad['y'])
            else: a,b=[coords[n] for n in nodes]
            ax.plot([a[0],b[0]],[a[1],b[1]],'--',color='#176ca4',lw=1,zorder=5)
            tag=f'D{index}';device_legend.append(tag+' = '+' ∥ '.join(i['name'] for i in items))
            offset=(20,0) if '0' in nodes else (0,18)
            ax.annotate(tag,((a[0]+b[0])/2,(a[1]+b[1])/2),xytext=offset,textcoords='offset points',ha='center',fontsize=8,color='#176ca4',zorder=8)
        ax.figure.text(.56,.052,'；'.join(device_legend),fontsize=7.8,color='#176ca4')
        names=('drain','rf','bias') if net['role']=='out' else ('source','gate','bias')
        descriptions=('Drain','RF 隔直后','VDD') if net['role']=='out' else ('RF 输入','Gate','VGS')
        for i,name in enumerate(names):
            node=port_net(graph,name);p=next(p for p in net['ports'] if p['net']==node);point=(p['x'],p['y'])
            ax.plot(*point,'o',ms=4,mfc='white',mec='#204b70',zorder=8)
            ax.annotate(f'P{i+1} · {descriptions[i]}',point,xytext=((-23,-17),(25,-17),(-26,-4))[i],textcoords='offset points',ha='center',fontsize=8,color='#204b70',zorder=8)
        for node,cids in graph.net_to_comps.items():
            if len(cids)==1 and graph.components[next(iter(cids))].comp_type=='TL':
                ax.annotate('开路',coords[node],xytext=(18,-15),textcoords='offset points',fontsize=8,color='#9f3030',arrowprops=dict(arrowstyle='-',color='#9f3030',lw=.6))
        ax.set_xlim(x0-.22*width,x1+.22*width);ax.set_ylim(y0-.15*height,y1+.16*height)
        ax.set_aspect('equal');ax.set_xlabel('x (mm)');ax.set_ylabel('y (mm)')
        ax.set_title('View (b) 共享几何模型 · 按比例',fontsize=12,color='#20364b',pad=18)
        ax.grid(color='#e8edf1',lw=.5)
        for spine in ax.spines.values(): spine.set_color('#c7d1da')

    def _render_tee_schematic(self, ax, topo):
        """为真实三通分配独立器件槽位；所有坐标仅用于不按比例原理图。"""
        y = 3.2
        tees = {t.nets[0]: t for t in topo['tees']}
        coords = {}
        x = 1.8
        def wire(a, b):
            ax.plot([a[0],b[0]],[a[1],b[1]],color='#455A64',lw=1.5,zorder=2)
        def line_symbol(tl, start, end, vertical=False):
            cx,cy=(start[0]+end[0])/2,(start[1]+end[1])/2
            w,h=(.6,1.1) if vertical else (1.15,.55)
            wire(start,(cx,cy-h/2) if vertical else (cx-w/2,cy))
            wire((cx,cy+h/2) if vertical else (cx+w/2,cy),end)
            ax.add_patch(patches.Rectangle((cx-w/2,cy-h/2),w,h,fc='#FFF9E6',ec='#D98120',lw=1.2,zorder=4))
            wn,ln=topo['variables'][tl.comp_id]
            label=f"{tl.comp_id}\n{wn}={tl.params['W']:.6f}\n{ln}={tl.params.get('netlist_L',tl.params['L']):.6f} mm"
            bias = vertical and tl in topo['bias_tls']
            ax.text(cx-.5 if bias else cx+.5 if vertical else cx,cy if vertical else cy+.55,label,
                    ha='right' if bias else 'left' if vertical else 'center',va='center' if vertical else 'bottom',fontsize=6.4,color='#176ca4')
        # 独立预留三通左右引脚空间，微带符号不得占用该空间。
        for i,node in enumerate(topo['main_nodes']):
            if node in tees:
                coords[node]=x+.65
                x+=1.3
            else: coords[node]=x
            if i < len(topo['main_nodes'])-1:
                nxt=topo['main_nodes'][i+1]
                element=next((c for c in topo['main_comps'] if node in c.nets and nxt in c.nets),None)
                if element is None:
                    raise ValueError(f'主路径缺少连接元件: {node} -> {nxt}')
                if element.comp_type == 'TL':
                    line_symbol(element,(x,y),(x+3.4,y));x+=3.4
                elif element.comp_type in ('R','C') and 'stab' in element.comp_id.lower():
                    self._draw_parallel_rc_symbol(ax,x,x+3.0,y,topo['r_stab'],topo['c_stab']);x+=3.0
                elif element.comp_type == 'C':
                    wire((x,y),(x+.875,y));self._draw_capacitor_symbol(ax,x+1.0,y,element.comp_id,element.params['C'])
                    wire((x+1.125,y),(x+2,y));x+=2.0
                else:
                    raise ValueError(f'不支持的主路径元件: {element.comp_id}')
        # 三通两侧连线只到器件引脚；器件内部不以普通节点短接符号表示。
        for node,cx in coords.items():
            if node in tees:
                wire((cx-.65,y),(cx-.42,y));wire((cx+.42,y),(cx+.65,y))
        left=min(coords.values())-.65 if topo['main_nodes'][0] in tees else min(coords.values())
        right=max(coords.values())+.65 if topo['main_nodes'][-1] in tees else max(coords.values())
        self._draw_port_symbol(ax,left-1.5,y,'Port 1','RF 输入 · 50 Ω' if topo['is_input'] else 'Drain','#1976D2','left')
        wire((left-1.18,y),(left,y))
        wire((right,y),(right+1.0,y))
        self._draw_port_symbol(ax,right+1.32,y,'Port 2','Gate' if topo['is_input'] else 'RF 输出 · 50 Ω','#388E3C','right')
        ymax,ymin=7.0,-1.8
        junction_nodes=set(tees).intersection(coords)
        junction_nodes.update(n for n in topo['main_nodes'] if topo['main_stubs'].get(n)
                              or any(n in c.nets for c in topo['bias_tls']))
        for node in sorted(junction_nodes,key=lambda n:coords[n]):
            cx=coords[node]
            chains=topo['main_stubs'].get(node,[])
            branch = next((c for c in topo['bias_tls'] if node in c.nets),None)
            chain=topo['bias_tls'] if branch else (chains[0] if chains else [])
            direction=1 if branch else int(chain[0].params.get('layout_side',-1)) if chain else -1
            by=y+direction*.9
            wire((cx,y+direction*.45),(cx,by))
            bypass_y=None
            bypass_prev=bypass_next=None
            bypass_tl=next((item for chains in topo['bias_stubs'].values() for chain in chains
                            for item in chain if item.params.get('interface_role','').endswith('_bypass_interface')),None)
            bypass_node=next((n for n in bypass_tl.nets if n in topo['bias_nodes']),None) if bypass_tl else None
            for idx,tl in enumerate(chain):
                end=by+direction*(3.2 if branch else 2.0)
                if (bypass_node and idx+1 < len(chain) and bypass_node in tl.nets
                        and bypass_node in chain[idx+1].nets):
                    bypass_y=end
                    bypass_prev,bypass_next=tl,chain[idx+1]
                line_symbol(tl,(cx,by),(cx,end),True);by=end
            if branch:
                wire((cx,by),(cx,by+.9))
                self._draw_port_symbol(ax,cx,by+1.2,'Port 3','VGS' if topo['is_input'] else 'VDD','#8E24AA','top')
                if topo['c_bypass']:
                    yy=bypass_y if bypass_y is not None else by
                    if bypass_tl:
                        tee=tees.get(bypass_node)
                        if bypass_y is None or tee is None or tee.params['attached'].count(bypass_tl.comp_id)!=1:
                            raise ValueError('偏置去耦接口缺少可定位的 MTEE 或端口连接')
                        outline=[(cx-.17,yy-.42),(cx+.17,yy-.42),(cx+.17,yy-.16),
                                 (cx+.45,yy-.16),(cx+.45,yy+.16),(cx+.17,yy+.16),
                                 (cx+.17,yy+.42),(cx-.17,yy+.42)]
                        ax.add_patch(patches.Polygon(outline,fc='#E8EAF6',ec='#3949AB',lw=1.2,zorder=12))
                        attached=tee.params['attached']
                        for item,dx,dy in ((bypass_prev,0,-.30),(bypass_next,0,.30),(bypass_tl,.32,0)):
                            if attached.count(item.comp_id)!=1:
                                raise ValueError(f'{tee.comp_id}: {item.comp_id} 端口映射不唯一')
                            ax.text(cx+dx,yy+dy,str(attached.index(item.comp_id)+1),fontsize=5.5,
                                    color='#3949AB',ha='center',va='center',zorder=13)
                        label=f"{tee.params['model']} {tee.comp_id}\n"+'  '.join(f"W{i}={tee.params[f'W{i}']:.3f}" for i in (1,2,3))+' mm'
                        ax.text(cx+4.2,yy+1.8,label,ha='left',va='bottom',fontsize=6.3,
                                color='#3949AB',bbox=dict(fc='white',ec='none',alpha=.9))
                        line_symbol(bypass_tl,(cx+.45,yy),(cx+4.4,yy));xx=cx+4.4
                    else:
                        wire((cx,yy),(cx+1.5,yy));xx=cx+1.5
                    wire((xx,yy),(xx,yy-.35))
                    self._draw_capacitor_symbol(ax,xx,yy-.5,topo['c_bypass'].comp_id,topo['c_bypass'].params['C'],'vertical')
                    wire((xx,yy-.65),(xx,yy-1));self._draw_ground_symbol(ax,xx,yy-1)
                ymax=max(ymax,by+2)
            else:
                ax.plot(cx,by+direction*.2,'o',mfc='white',mec='#B64A35',ms=4)
                wire((cx,by),(cx,by+direction*.16));ax.text(cx,by+direction*.5,'开路',ha='center',fontsize=7,color='#B64A35')
                if direction > 0: ymax=max(ymax,by+.9)
                else: ymin=min(ymin,by-.9)
                for other in chains[1:]:
                    side = int(other[0].params.get('layout_side', -direction))
                    if side == direction or len(other) != 1 or tees[node].params['model'] != 'MSCROSS':
                        raise ValueError(f'{node}: 多支节方向或四通映射无法唯一绘制')
                    start, end = y+side*.9, y+side*2.9
                    wire((cx,y+side*.45),(cx,start))
                    line_symbol(other[0],(cx,start),(cx,end),True)
                    wire((cx,end),(cx,end+side*.16))
                    ax.plot(cx,end+side*.2,'o',mfc='white',mec='#B64A35',ms=4)
                    ax.text(cx,end+side*.5,'开路',ha='center',fontsize=7,color='#B64A35')
                    if side > 0: ymax=max(ymax,end+.9)
                    else: ymin=min(ymin,end-.9)
        self._draw_tees(ax,topo,coords)
        ax.text(left-2,ymax+.6,'View (a) 网表原理图 · 独立接头器件（不按比例）',fontsize=11,weight='bold',color='#263238')
        ax.set_xlim(left-2.5,right+3);ax.set_ylim(ymin-1,ymax+1.3)

    def _draw_tees(self, ax, topo, node_coords):
        """仅显示网表中存在的三通；符号不代表新增铜箔或额外器件。"""
        for tee in topo.get('tees', []):
            if tee.nets[0] not in node_coords:
                if tee.nets[0] in topo['bias_nodes'] and any(
                    item.params.get('interface_role','').endswith('_bypass_interface')
                    for chain in topo['bias_stubs'].get(tee.nets[0],[]) for item in chain):
                    continue  # 已在偏置分叉位置绘制
                raise ValueError(f'{tee.comp_id}: 无法定位原网表三通，停止出图')
            x, y = node_coords[tee.nets[0]], 3.2
            chains = topo['main_stubs'].get(tee.nets[0], [])
            direction = int(chains[0][0].params.get('layout_side',-1)) if chains else 1
            if tee.params['model'] == 'MSCROSS':
                if len(chains) != 2 or {int(c[0].params.get('layout_side',0)) for c in chains} != {-1,1}:
                    raise ValueError(f'{tee.comp_id}: 四通双支节无法唯一定位')
                vertices = [(x-.42,y-.17),(x-.17,y-.17),(x-.17,y-.45),(x+.17,y-.45),
                            (x+.17,y-.17),(x+.42,y-.17),(x+.42,y+.17),(x+.17,y+.17),
                            (x+.17,y+.45),(x-.17,y+.45),(x-.17,y+.17),(x-.42,y+.17)]
                ax.add_patch(patches.Polygon(vertices,fc='#E8EAF6',ec='#3949AB',lw=1.2,zorder=12))
                index = topo['main_nodes'].index(tee.nets[0])
                before = next((c.comp_id for c in topo['main_tls'] if tee.nets[0] in c.nets
                               and topo['main_nodes'][index-1] in c.nets),None)
                branch_sides = {chain[0].comp_id:int(chain[0].params['layout_side']) for chain in chains}
                for i,cid in enumerate(tee.params['attached'],1):
                    if cid == before: dx,dy = -.30,0
                    elif cid in branch_sides: dx,dy = 0,.33*branch_sides[cid]
                    elif cid is not None: dx,dy = .30,0
                    else: raise ValueError(f'{tee.comp_id}: 端口 {i} 无法映射')
                    ax.text(x+dx,y+dy,str(i),fontsize=5.5,color='#3949AB',ha='center',va='center',zorder=13)
                label = f"MSCROSS {tee.comp_id}\n"+'  '.join(f"W{i}={tee.params[f'W{i}']:.3f}" for i in (1,2,3,4))+' mm'
                ax.text(x,y-1.05,label,ha='center',va='top',fontsize=6.1,color='#3949AB',zorder=13)
                continue
            vertices = [(x-.42,y-.17),(x+.42,y-.17),(x+.42,y+.17),
                        (x+.16,y+.17),(x+.16,y+.45),(x-.16,y+.45),
                        (x-.16,y+.17),(x-.42,y+.17)]
            if direction < 0: vertices = [(a, 2*y-b) for a,b in vertices]
            ax.add_patch(patches.Polygon(vertices,fc='#E8EAF6',ec='#3949AB',lw=1.2,zorder=12))
            label = f"{tee.params['model']}\n{tee.comp_id}\n" + '\n'.join(f"W{i}={tee.params[f'W{i}']:.3f} mm" for i in (1,2,3))
            ax.text(x,y- .55 if direction>0 else y+.7,label,
                    ha='center',va='top' if direction>0 else 'bottom',fontsize=6.4,color='#3949AB',zorder=13)
            # 端口编号依据原网表端子，不用相邻线宽重推。
            index = topo['main_nodes'].index(tee.nets[0])
            before = [c for c in topo['main_tls'] if tee.nets[0] in c.nets
                      and topo['main_nodes'][index-1] in c.nets] if index else []
            offsets = []
            for i, cid in enumerate(tee.params['attached']):
                if i == 2: offsets.append((0,.42*direction))
                elif cid in [c.comp_id for c in before]: offsets.append((-.30,0))
                elif cid is not None: offsets.append((.30,0))
                else: offsets.append((-.30 if index == 0 else .30,0))
            for i, (dx,dy) in enumerate(offsets,1):
                ax.text(x+dx,y+dy,str(i),fontsize=5.5,color='#3949AB',ha='center',va='center',zorder=13)

    def _draw_capacitor_symbol(self, ax, cx, cy, name, c_val, orientation='horizontal'):
        plate_len = 0.7
        gap = 0.25
        pn_label = f"{c_val:g} pF · ADS C"
        if orientation == 'horizontal':
            ax.plot([cx - gap/2.0, cx - gap/2.0], [cy - plate_len/2.0, cy + plate_len/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.plot([cx + gap/2.0, cx + gap/2.0], [cy - plate_len/2.0, cy + plate_len/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.text(cx, cy + plate_len/2.0 + 0.25, f"{name}", ha='center', va='bottom', fontsize=8.0, fontweight='bold', color='#263238')
            ax.text(cx, cy - plate_len/2.0 - 0.25, pn_label, ha='center', va='top', fontsize=6.5, color='#0277BD', fontweight='bold')
        else:
            ax.plot([cx - plate_len/2.0, cx + plate_len/2.0], [cy + gap/2.0, cy + gap/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.plot([cx - plate_len/2.0, cx + plate_len/2.0], [cy - gap/2.0, cy - gap/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.text(cx + plate_len/2.0 + 0.3, cy, f"{name}\n{pn_label}", ha='left', va='center', fontsize=6.5, color='#0277BD', fontweight='bold')

    def _draw_port_symbol(self, ax, px, py, port_label, desc, color, align='left'):
        circ = patches.Circle((px, py), 0.32, fc=color, ec='#000000', lw=1.2, zorder=6)
        ax.add_patch(circ)
        p_txt = port_label.replace("Port ", "P") if "Port" in port_label else port_label
        ax.text(px, py, p_txt, ha='center', va='center', fontsize=8.0, fontweight='bold', color='#FFFFFF', zorder=7)

        offset_x = 0.5 if align in ['left', 'right'] else 0.0
        offset_y = 0.5 if align == 'top' else -0.5 if align == 'bottom' else 0.0
        ha_val = 'right' if align == 'left' else 'left' if align == 'right' else 'center'
        va_val = 'center' if align in ['left', 'right'] else 'bottom' if align == 'top' else 'top'

        ax.text(px + (0.45 if align == 'right' else -0.45 if align == 'left' else 0),
                py + (0.55 if align == 'top' else -0.55 if align == 'bottom' else 0),
                f"{desc}", ha=ha_val, va=va_val, fontsize=7.8, fontweight='bold', color=color)

    def _draw_ground_symbol(self, ax, gx, gy):
        ax.plot([gx - 0.35, gx + 0.35], [gy, gy], color='#263238', lw=2.0)
        ax.plot([gx - 0.22, gx + 0.22], [gy - 0.12, gy - 0.12], color='#263238', lw=1.6)
        ax.plot([gx - 0.1, gx + 0.1], [gy - 0.24, gy - 0.24], color='#263238', lw=1.2)

    def _draw_msub_box(self, ax, x0, y0):
        msub_box = patches.FancyBboxPatch((x0, y0), 5.5, 1.5, boxstyle="round,pad=0.1",
                                          fc='#ECEFF1', ec='#90A4AE', lw=1.0)
        ax.add_patch(msub_box)
        ax.text(x0 + 0.3, y0 + 1.1, "MSUB：基板参数见对应网表", fontsize=8.5, fontweight='bold', color='#37474F')
        ax.text(x0 + 0.3, y0 + 0.35, "微带尺寸单位：mm\nMLIN 净长与接头参考面分别表示",
                fontsize=7.2, color='#546E7A')

    def _draw_parallel_rc_symbol(self, ax, x_in, x_out, cy, r_comp, c_comp):
        """绘制并联 RC 稳定网络 (上路 C_Stab, 下路 R_Stab，严格正交走线并紧密连接端子)"""
        cx = (x_in + x_out) / 2.0
        h_offset = 0.90  # 收紧并联支路，同时保留元件及标注空间
        c_gap = 0.25
        rw = 1.0

        # 分流分支走线: x_in -> 直角上升/下降至支路高度 -> 直线连入器件左端子
        # 1. 左节点到上下分支的直角分流走线
        ax.plot([x_in, x_in + 0.4], [cy, cy], color='#37474F', lw=2.0)
        ax.plot([x_in + 0.4, x_in + 0.4], [cy - h_offset, cy + h_offset], color='#37474F', lw=2.0)
        # 上分支走线接入电容左极板 (cx - c_gap/2)
        ax.plot([x_in + 0.4, cx - c_gap/2.0], [cy + h_offset, cy + h_offset], color='#37474F', lw=2.0)
        # 下分支走线接入电阻左端子 (cx - rw/2)
        ax.plot([x_in + 0.4, cx - rw/2.0], [cy - h_offset, cy - h_offset], color='#37474F', lw=2.0)

        # 2. 上路电容: C_Stab (文字统一置于极板上方)
        c_val = c_comp.params.get('C', 15.0) if c_comp else 15.0
        c_name = c_comp.comp_id if c_comp else "C_Stab"
        plate_len = 0.75
        ax.plot([cx - c_gap/2.0, cx - c_gap/2.0], [cy + h_offset - plate_len/2.0, cy + h_offset + plate_len/2.0], color='#E65100', lw=2.6, zorder=4)
        ax.plot([cx + c_gap/2.0, cx + c_gap/2.0], [cy + h_offset - plate_len/2.0, cy + h_offset + plate_len/2.0], color='#E65100', lw=2.6, zorder=4)
        ax.text(cx, cy + h_offset + plate_len/2.0 + 0.25, f"{c_name}\n{c_val:g} pF · ADS C",
                ha='center', va='bottom', fontsize=6.5, fontweight='bold', color='#0277BD')

        # 3. 下路电阻: R_Stab (文字统一置于矩形下方)
        r_val = r_comp.params.get('R', 3.0) if r_comp else 3.0
        r_name = r_comp.comp_id if r_comp else "R_Stab"
        rh = 0.42
        ax.add_patch(patches.Rectangle((cx - rw/2.0, cy - h_offset - rh/2.0), rw, rh, fc='#E0F2F1', ec='#00695C', lw=1.5, zorder=4))
        ax.text(cx, cy - h_offset - rh/2.0 - 0.25, f"{r_name}\n({r_val:.1f}Ω 0402)", 
                ha='center', va='top', fontsize=6.5, fontweight='bold', color='#00695C')

        # 4. 右分支走线从器件右端子引出 -> 直角汇聚至 x_out
        # 上分支从电容右极板 (cx + c_gap/2) 引出
        ax.plot([cx + c_gap/2.0, x_out - 0.4], [cy + h_offset, cy + h_offset], color='#37474F', lw=2.0)
        # 下分支从电阻右端子 (cx + rw/2) 引出
        ax.plot([cx + rw/2.0, x_out - 0.4], [cy - h_offset, cy - h_offset], color='#37474F', lw=2.0)
        # 汇聚直角连接
        ax.plot([x_out - 0.4, x_out - 0.4], [cy - h_offset, cy + h_offset], color='#37474F', lw=2.0)
        ax.plot([x_out - 0.4, x_out], [cy, cy], color='#37474F', lw=2.0)

    def _render_input_schematic_view(self, ax: plt.Axes, topo: Dict[str, Any]):
        """专用: 阶段二 Source–Gate–VGS 栅极输入三端口原理图符号视角"""
        main_tls = topo['main_tls']
        bias_tls = topo['bias_tls']
        c_block = topo.get('c_block')
        c_bypass = topo.get('c_bypass')
        r_stab = topo.get('r_stab')
        c_stab = topo.get('c_stab')

        # 浅色边框与标题
        rect_border = patches.FancyBboxPatch((-1.0, -3.8), 19.0, 15.2, boxstyle="round,pad=0.2",
                                             ec='#CFD8DC', fc='#FFFFFF', lw=1.2)
        ax.add_patch(rect_border)
        ax.text(-0.5, 11.0, "View (a) 电路原理图符号拓扑 (Schematic View, ADS 工业规范)",
                fontsize=11.5, fontweight='bold', color='#263238', ha='left', va='top')

        p1_x, p1_y = 0.2, 3.2
        cb_x = 1.4
        feed_x = 2.6

        # --- Port 1 (50Ω 射频输入) ---
        p1_label = "Port 1\nSource (50Ω 射频源)\nRF Input"
        self._draw_port_symbol(ax, p1_x, p1_y, "Port 1", p1_label, '#0288D1', 'left')

        # --- C_Block_In (隔直电容) ---
        ax.plot([p1_x, cb_x - 0.25/2], [p1_y, p1_y], color='#37474F', lw=2.0)
        c_val = c_block.params.get('C', 15.0) if c_block else 15.0
        cb_name = c_block.comp_id if c_block else "C_Block_In"
        self._draw_capacitor_symbol(ax, cb_x, p1_y, cb_name, c_val, orientation='horizontal')
        ax.plot([cb_x + 0.25/2, feed_x], [p1_y, p1_y], color='#37474F', lw=2.0)
        ax.plot(feed_x, p1_y, 'o', color='#263238', markersize=4, zorder=5)

        # --- 4节级联微带阶梯 (串联主干) ---
        n_main = max(1, len(main_tls))
        main_span = 6.2
        seg_len = main_span / n_main
        curr_x = feed_x

        node_coords = {topo['main_nodes'][0]: curr_x}
        for idx, tl in enumerate(main_tls):
            next_x = curr_x + seg_len
            cx = (curr_x + next_x) / 2.0
            w = tl.params.get('W', 1.6)
            l = tl.params.get('netlist_L', tl.params.get('L', 3.0))

            b_w = seg_len * 0.72
            b_h = 0.85
            ax.add_patch(patches.Rectangle((cx - b_w/2, 3.2 - b_h/2), b_w, b_h, fc='#FFF9C4', ec='#F57F17', lw=1.4, zorder=4))
            ax.plot([curr_x, cx - b_w/2], [3.2, 3.2], color='#37474F', lw=2.0)
            ax.plot([cx + b_w/2, next_x], [3.2, 3.2], color='#37474F', lw=2.0)
            ax.plot(next_x, 3.2, 'o', color='#263238', markersize=4, zorder=5)

            lbl_y = 3.2 + b_h/2 + 0.15 if idx % 2 == 0 else 3.2 - b_h/2 - 0.15
            va = 'bottom' if idx % 2 == 0 else 'top'
            ax.text(cx, lbl_y, f"{tl.comp_id}\nW={w:.2f}\nL={l:.2f}", ha='center', va=va, fontsize=7.0, fontweight='bold', color='#0277BD')
            curr_x = next_x
            for node in tl.nets:
                if node not in node_coords:
                    node_coords[node] = next_x

        # curr_x 此时处于 net_net_tee11 (栅端分流汇聚点)
        tee_x = curr_x
        ax.plot(tee_x, 3.2, 'o', color='#263238', markersize=5.5, zorder=6)

        # --- 分支 1: 向上垂直引出低通栅偏置网络 (Bias Path) ---
        if bias_tls:
            n_bias = len(bias_tls)
            b_step_h = 4.4 / max(1, n_bias)
            by = 3.2
            for b_idx, b_tl in enumerate(bias_tls):
                nxt_by = by + b_step_h
                b_cy = (by + nxt_by) / 2.0
                bw = b_tl.params.get('W', 1.0)
                bl = b_tl.params.get('netlist_L', b_tl.params.get('L', 4.0))
                box_h = b_step_h * 0.72
                ax.add_patch(patches.Rectangle((tee_x - 0.38, b_cy - box_h/2), 0.76, box_h, fc='#EFEBE9', ec='#6D4C41', lw=1.2, zorder=4))
                ax.plot([tee_x, tee_x], [by, b_cy - box_h/2], color='#37474F', lw=2.0)
                ax.plot([tee_x, tee_x], [b_cy + box_h/2, nxt_by], color='#37474F', lw=2.0)
                ax.plot(tee_x, nxt_by, 'o', color='#263238', markersize=4, zorder=5)
                ax.text(tee_x - 0.5, b_cy, f"{b_tl.comp_id}\nW={bw:.2f}\nL={bl:.2f}", ha='right', va='center', fontsize=6.8, fontweight='bold', color='#4E342E')
                by = nxt_by

            # 偏置顶端 -> Port 3 (VGS 栅偏置源)
            p3_y = by + 1.2
            ax.plot([tee_x, tee_x], [by, p3_y - 0.35], color='#37474F', lw=2.0)
            self._draw_port_symbol(ax, tee_x, p3_y, "Port 3", "Port 3\nVGS 栅偏置接口", '#8E24AA', 'top')

            # C_Bypass_Gate 旁路去耦电容向右引出接地
            byp_x = tee_x + 1.4
            c_byp_val = c_bypass.params.get('C', 15.0) if c_bypass else 15.0
            ax.plot([tee_x, byp_x], [by + 0.2, by + 0.2], color='#37474F', lw=2.0)
            ax.plot([byp_x, byp_x], [by + 0.2, by - 0.2], color='#37474F', lw=2.0)
            byp_name = c_bypass.comp_id if c_bypass else "C_Bypass_Gate"
            self._draw_capacitor_symbol(ax, byp_x, by - 0.35, byp_name, c_byp_val, orientation='vertical')
            gnd_y = by - 1.0
            ax.plot([byp_x, byp_x], [by - 0.5, gnd_y], color='#37474F', lw=2.0)
            self._draw_ground_symbol(ax, byp_x, gnd_y)

        # --- 分支 2: 向右串接 R_Stab // C_Stab 并联稳定网络 ---
        # rc_in_x 向右平移至 tee_x + 2.5，彻底避开上方偏置旁路网络的水平投影
        rc_in_x = tee_x + 2.5
        rc_span = 2.6
        rc_out_x = rc_in_x + rc_span
        ax.plot([tee_x, rc_in_x], [3.2, 3.2], color='#37474F', lw=2.0)
        self._draw_parallel_rc_symbol(ax, rc_in_x, rc_out_x, 3.2, r_stab, c_stab)

        # --- 终端: Port 2 (Gate 栅极接口) ---
        p2_x = rc_out_x + 1.5
        ax.plot([rc_out_x, p2_x - 0.35], [3.2, 3.2], color='#37474F', lw=2.0)
        p2_label = "Port 2\nGate (管芯栅极)\nCGH40010F 模型接口"
        self._draw_port_symbol(ax, p2_x, 3.2, "Port 2", p2_label, '#E65100', 'right')

        # 左下角 MSUB 基板卡
        self._draw_msub_box(ax, -0.6, -3.2)
        self._draw_tees(ax, topo, node_coords)
        ax.set_xlim(-1.2, 18.5)
        ax.set_ylim(-3.8, 11.5)


def render_stage_candidate(netlist_path, image_path, summary_path, dpi=300):
    """按阶段摘要核对来源后绘图；失败时不覆盖旧图。"""
    netlist_path, image_path, summary_path = map(Path, (netlist_path,image_path,summary_path))
    summary = json.loads(summary_path.read_text(encoding='utf8'))
    digest = hashlib.sha256(netlist_path.read_bytes()).hexdigest()
    candidates = summary.get('candidates') or []
    if candidates and candidates[0].get('sha256') != digest:
        raise ValueError('阶段摘要与候选网表指纹不一致，拒绝出图')
    state = summary.get('performance_pass')
    label = ('无源阶段候选：目标与约束已通过' if state is True else
             '无源阶段候选：尚未达到全部目标' if state is False else '网络候选：性能状态未确认')
    temp = image_path.with_name(image_path.stem+'_'+uuid.uuid4().hex+'.tmp.png')
    try:
        CircuitSchematicRenderer(dpi=dpi).render_from_file(str(netlist_path),str(temp),generation_info=label)
        if hashlib.sha256(netlist_path.read_bytes()).hexdigest() != digest:
            raise RuntimeError('绘图时网表发生变化，拒绝覆盖结果图')
        os.replace(temp,image_path)
    finally:
        if temp.exists(): temp.unlink()
    return str(image_path)
