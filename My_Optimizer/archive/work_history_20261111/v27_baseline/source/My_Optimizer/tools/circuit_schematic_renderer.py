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
import math
from typing import Dict, List, Optional, Tuple, Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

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

        components: List[CircuitComponentData] = []
        circuit_name = "Evolved_Network"

        with open(netlist_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()

        for line in lines:
            line_str = line.strip()
            if not line_str or line_str.startswith(';') or line_str.startswith('#') or line_str.startswith('model') or line_str.startswith('Sweep') or line_str.startswith('S_Param'):
                if 'CircuitGraph:' in line_str:
                    parts = line_str.split('CircuitGraph:')
                    if len(parts) > 1:
                        circuit_name = parts[1].strip()
                continue

            # 解析电容: C:C_Block net_N_main_rf N_P2 C=15.000 pF
            c_match = re.match(r'C:(\w+)\s+(\S+)\s+(\S+)\s+C=([\d\.]+)\s*pF', line_str, re.IGNORECASE)
            if c_match:
                cid, n1, n2, val = c_match.groups()
                components.append(CircuitComponentData(cid, 'C', {'C': float(val)}, [n1, n2]))
                continue

            # 解析电阻: R:R_Stab net_net_tee11 N_P2 R=3.000 ; Package="0402"
            r_match = re.match(r'R:(\w+)\s+(\S+)\s+(\S+)\s+R=([\d\.]+)', line_str, re.IGNORECASE)
            if r_match:
                rid, n1, n2, val = r_match.groups()
                components.append(CircuitComponentData(rid, 'R', {'R': float(val)}, [n1, n2]))
                continue

            # 解析微带线: MLIN:TL_main N_P1 net_N_main_rf W=1.606 mm L=6.744 mm
            ml_match = re.match(r'MLIN:(\w+)\s+(\S+)\s+(\S+)\s+W=([\d\.]+)\s*mm\s+L=([\d\.]+)\s*mm', line_str, re.IGNORECASE)
            if ml_match:
                cid, n1, n2, w, l = ml_match.groups()
                components.append(CircuitComponentData(cid, 'TL', {'W': float(w), 'L': float(l)}, [n1, n2]))
                continue

            # 解析端口: Port:P1 N_P1 0 Num=1 Z=50.0000
            p_match = re.match(r'Port:(\w+)\s+(\S+)\s+(\S+)\s+Num=(\d+)\s+Z=([\d\.]+)', line_str, re.IGNORECASE)
            if p_match:
                pid, n1, n2, num, z0 = p_match.groups()
                components.append(CircuitComponentData(f"Port_{num}", 'Port', {'Num': int(num), 'Z0': float(z0)}, [n1, n2]))
                continue

        return components, circuit_name

    @staticmethod
    def extract_from_graph(graph) -> Tuple[List[CircuitComponentData], str]:
        """从 CircuitGraph 内存对象直接提取组件数据"""
        components: List[CircuitComponentData] = []
        circuit_name = getattr(graph, 'graph_id', 'Evolved_Circuit')

        for c_id, comp in graph.components.items():
            nets = graph.comp_to_nets.get(c_id, [])
            c_type = comp.comp_type
            params = dict(comp.params) if comp.params else {}
            components.append(CircuitComponentData(c_id, c_type, params, nets))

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
            if c.comp_type == 'Port':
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
        }

    def render(
        self,
        components: List[CircuitComponentData],
        save_path: str,
        circuit_name: str = "Proposed_Dual_Fidelity_Network",
        generation_info: str = "最新世代最优收敛个体"
    ) -> str:
        """
        核心渲染主函数: 绘制原理图 + 物理版图双视角一体化面板
        """
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        topo = self._analyze_topology(components)
        is_output = topo['is_output']

        fig = plt.figure(figsize=(18, 9.6), dpi=self.dpi)
        fig.patch.set_facecolor('#F8F9FA')

        # 顶部全局标题栏
        if is_output:
            main_title = "可生长不规则 Drain–RF–VDD 漏极输出网络 —— 最优拓扑与物理版图"
            sub_title = f"电路标识: {circuit_name}  |  状态: {generation_info}  |  器件: CGH40010F Drain (28V)  |  基板: Rogers 4350B"
        else:
            main_title = "可生长不规则 Source–Gate–VGS 栅极输入网络 —— 最优拓扑与物理版图"
            sub_title = f"电路标识: {circuit_name}  |  状态: {generation_info}  |  器件: CGH40010F Gate (VGS=-2.7V)  |  基板: Rogers 4350B"

        fig.text(0.5, 0.965, main_title, ha='center', va='top', fontsize=16, fontweight='bold', color='#1A237E')
        fig.text(0.5, 0.932, sub_title, ha='center', va='top', fontsize=10.5, color='#455A64')

        # 划分子图: 左侧为原理图 (Schematic View), 右侧为物理版图 (Physical Layout View)
        ax_sch = fig.add_axes([0.04, 0.08, 0.48, 0.81])
        ax_lay = fig.add_axes([0.56, 0.08, 0.41, 0.81])

        # 1. 渲染原理图视角
        self._render_schematic_view(ax_sch, topo)

        # 2. 渲染物理版图视角
        self._render_layout_view(ax_lay, topo)

        plt.savefig(save_path, dpi=self.dpi, facecolor=fig.get_facecolor(), edgecolor='none', bbox_inches='tight')
        plt.close(fig)
        return save_path

    def render_from_file(self, netlist_path: str, save_path: str, generation_info: Optional[str] = None) -> str:
        """从网表文件一键渲染"""
        comps, name = self.parse_netlist_file(netlist_path)
        if generation_info is None:
            if "best_3port" in netlist_path or "output" in netlist_path:
                generation_info = "输出三端口最优个体"
            elif "best_input" in netlist_path or "input" in netlist_path:
                generation_info = "输入三端口最优个体"
            elif "skeleton" in netlist_path:
                generation_info = "演化初始极简单主干骨架种子 (Initial Minimal Single-Line Skeleton)"
            else:
                generation_info = "最新演化电路"
        return self.render(comps, save_path, circuit_name=name, generation_info=generation_info)

    def render_from_graph(self, graph, save_path: str, generation_info: Optional[str] = None) -> str:
        """从 CircuitGraph 内存对象一键渲染"""
        comps, name = self.extract_from_graph(graph)
        info = generation_info if generation_info else "内存 CircuitGraph 拓扑图"
        return self.render(comps, save_path, circuit_name=name, generation_info=info)

    def render_joint_dual_network(
        self,
        input_net_path: str,
        output_net_path: str,
        save_path: str,
        main_title: str = "阶段三双网合体协同微调 (CMA-ES) —— 输入与输出网络最优拓扑与物理版图全貌",
        sub_title: str = "器件: CGH40010F 10W GaN HEMT (VDS=28V, VGS=-2.7V)  |  基板: Rogers RO4350B (H=0.762mm, Er=3.66)  |  频段: 2.6–4.0 GHz"
    ) -> str:
        """
        核心渲染函数: 将输入网络与输出网络整合在同一张 300 DPI 出版级图纸中
        上半区: 输入网络 (原理图 View a + 物理版图 View b)
        下半区: 输出网络 (原理图 View a + 物理版图 View b)
        """
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        comps_in, name_in = self.parse_netlist_file(input_net_path)
        comps_out, name_out = self.parse_netlist_file(output_net_path)
        topo_in = self._analyze_topology(comps_in)
        topo_out = self._analyze_topology(comps_out)

        fig = plt.figure(figsize=(18, 18), dpi=self.dpi)
        fig.patch.set_facecolor('#F8F9FA')

        # 顶部全局标题栏
        fig.text(0.5, 0.985, main_title, ha='center', va='top', fontsize=16, fontweight='bold', color='#1A237E')
        fig.text(0.5, 0.965, sub_title, ha='center', va='top', fontsize=11, color='#455A64')

        # 上半区: 输入匹配网络
        fig.text(0.04, 0.945, '【输入匹配网络】Source–Gate–VGS 栅极网络 (纯串联阶梯变换 + 栅偏扼流 + 稳定回路)',
                 fontsize=12.5, fontweight='bold', color='#0D47A1')
        ax_in_sch = fig.add_axes([0.04, 0.525, 0.48, 0.41])
        ax_in_lay = fig.add_axes([0.56, 0.525, 0.41, 0.41])
        self._render_schematic_view(ax_in_sch, topo_in)
        self._render_layout_view(ax_in_lay, topo_in)

        # 下半区: 输出匹配网络
        fig.text(0.04, 0.475, '【输出匹配网络】Drain–RF–VDD 漏极网络 (前置解耦阶梯 + 自适应谐波支节 + 后级自由阶梯)',
                 fontsize=12.5, fontweight='bold', color='#B71C1C')
        ax_out_sch = fig.add_axes([0.04, 0.055, 0.48, 0.41])
        ax_out_lay = fig.add_axes([0.56, 0.055, 0.41, 0.41])
        self._render_schematic_view(ax_out_sch, topo_out)
        self._render_layout_view(ax_out_lay, topo_out)

        plt.savefig(save_path, dpi=self.dpi, facecolor=fig.get_facecolor(), edgecolor='none', bbox_inches='tight')
        plt.close(fig)
        return save_path

    # =========================================================================
    # 视角 A: 原理图符号视角 (自适应 3 端口输出 vs 2 端口输入)
    # =========================================================================
    def _render_schematic_view(self, ax: plt.Axes, topo: Dict[str, Any]):
        ax.set_facecolor('#FFFFFF')
        ax.axis('off')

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
            l = tl.params.get('L', 3.0)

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

        p2_label = "Port 2\nRF Output (50Ω 负载)\nZ_load=50Ω" if is_output else "Port 2\nGate (CGH40010F 栅极)\nZ_gate=2.78+8.2jΩ"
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
                    st_l = st.params.get('L', 4.0)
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
                bl = b_tl.params.get('L', 4.0)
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
                    tr_l = tr.params.get('L', 4.5)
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
            self._draw_port_symbol(ax, feed_x, p3_y, "Port 3", "Port 3\n+28V VDD 偏置源", '#C2185B', 'top')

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
            bl = b_tl.params.get('L', 17.9)
            bias_x = curr_x
            ax.plot([bias_x, bias_x], [3.2, 5.0], color='#37474F', lw=2.0)
            ax.add_patch(patches.Rectangle((bias_x - 0.38, 5.0), 0.76, 1.8, fc='#EFEBE9', ec='#6D4C41', lw=1.2, zorder=4))
            ax.text(bias_x + 0.5, 5.9, f"{b_tl.comp_id} (λ/4 高阻线)\nW={bw:.2f}\nL={bl:.2f}", ha='left', va='center', fontsize=7.2, fontweight='bold', color='#4E342E')
            ax.plot([bias_x, bias_x], [6.8, 7.8], color='#37474F', lw=2.0)
            # VGS 栅极直流馈电符
            self._draw_port_symbol(ax, bias_x, 8.2, "VGS", "VGS 栅极偏置\n(-2.7V DC, 交流地)", '#8E24AA', 'top')

        # 左下角 MSUB 基板卡
        self._draw_msub_box(ax, -0.6, -3.2)
        ax.set_xlim(-1.2, 17.5)
        ax.set_ylim(-3.8, 11.5)

    # =========================================================================
    # 视角 B: 物理版图几何视角 (真实微带尺度与铜箔阶梯布局)
    # =========================================================================
    def _render_layout_view(self, ax: plt.Axes, topo: Dict[str, Any]):
        ax.set_facecolor('#FFFFFF')
        ax.axis('off')

        if topo.get('is_input', False):
            self._render_input_layout_view(ax, topo)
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

        # 浅色边框与基板背景 (自适应宽阔尺寸)
        rect_border = patches.FancyBboxPatch((-2.5, -14.0), 34.5, 39.5, boxstyle="round,pad=0.2",
                                             ec='#CFD8DC', fc='#FFFFFF', lw=1.2)
        ax.add_patch(rect_border)
        ax.text(-0.8, 24.2, "View (b) 微带物理版图 (Physical Layout View, 真实微带几何尺度)",
                fontsize=11.5, fontweight='bold', color='#263238', ha='left', va='top')

        sub_box = patches.Rectangle((-1.8, -13.2), 33.0, 36.5, fc='#FFFDE7', ec='#FFB300', lw=1.5, linestyle='--')
        ax.add_patch(sub_box)
        ax.text(-1.0, -12.5, "介质基板: Rogers 4350B (Er=3.66, H=0.762mm, T=35μm Cu)", fontsize=9, color='#B78103', fontweight='bold')

        # 1. Port 1 焊盘
        w_first = main_tls[0].params.get('W', 2.0) if main_tls else 2.0
        pad_len = 1.2
        lay_curr_x = 0.0
        p1_col = '#1976D2' if is_output else '#0288D1'
        ax.add_patch(patches.Rectangle((lay_curr_x, -w_first/2.0), pad_len, w_first, fc=p1_col, ec='#0D47A1', lw=1.5))
        ax.text(lay_curr_x - 0.4, 0, f"Port 1\n({'Drain' if is_output else 'Source'})", ha='right', va='center', fontsize=8.5, fontweight='bold', color=p1_col)
        lay_curr_x += pad_len

        # 2. 主干串联微带 (Copper Polygons)
        lay_node_x = {main_nodes[0]: lay_curr_x}
        for idx, tl in enumerate(main_tls):
            w = tl.params.get('W', 2.0)
            l = tl.params.get('L', 3.0)
            ax.add_patch(patches.Rectangle((lay_curr_x, -w/2.0), l, w, fc='#D77A23', ec='#7A3906', lw=1.2, zorder=4))
            
            # 若微带长度较短 (如 < 2.0mm)，将标注错开引出，防止文字横向重叠
            cx = lay_curr_x + l/2.0
            if l < 2.2:
                side_top = (idx % 2 == 0)
                ty = (w/2.0 + 0.8) if side_top else (-w/2.0 - 0.8)
                va = 'bottom' if side_top else 'top'
                ax.plot([cx, cx], [w/2.0 if side_top else -w/2.0, ty], color='#8D6E63', lw=0.9, linestyle=':')
                ax.text(cx, ty, f"{tl.comp_id}\n({w:.2f}x{l:.2f})", ha='center', va=va, fontsize=5.8, fontweight='bold', color='#4E342E', zorder=6)
            else:
                ax.text(cx, 0, f"{tl.comp_id}\nW={w:.2f}\nL={l:.2f}", ha='center', va='center', fontsize=6.3, fontweight='bold', color='#FFFFFF', zorder=5)

            lay_curr_x += l
            if idx + 1 < len(main_nodes):
                lay_node_x[main_nodes[idx + 1]] = lay_curr_x

        # 3. C_Block (若有) 与 Port 2 焊盘
        if c_block:
            c_len = 1.6
            ax.add_patch(patches.Rectangle((lay_curr_x, -0.8/2.0), c_len, 0.8, fc='#FFF59D', ec='#F57F17', lw=1.2, zorder=4))
            ax.text(lay_curr_x + c_len/2.0, 0, f"{c_block.comp_id}\nGRM1555C1H150GA01\n(15pF 0402)", ha='center', va='center', fontsize=5.8, fontweight='bold', color='#E65100', zorder=5)
            lay_curr_x += c_len

        w_last = main_tls[-1].params.get('W', 2.0) if main_tls else 2.0
        p2_col = '#388E3C' if is_output else '#E65100'
        ax.add_patch(patches.Rectangle((lay_curr_x, -w_last/2.0), pad_len, w_last, fc=p2_col, ec='#1B5E20' if is_output else '#BF360C', lw=1.5))
        ax.text(lay_curr_x + pad_len + 0.4, 0, f"Port 2\n({'RF Out' if is_output else 'Gate'})", ha='left', va='center', fontsize=8.5, fontweight='bold', color=p2_col)

        # 4. 主干支节 (Stubs on Main Path, 支持单节及多段级联支节如 SIS)
        for node, chain_list in main_stubs.items():
            if not chain_list:
                continue
            st_x = lay_node_x.get(node, 5.0)
            for c_idx, chain in enumerate(chain_list):
                if not chain:
                    continue
                first_st = chain[0]
                is_top = 'top' in first_st.comp_id.lower() or (c_idx == 0 and len(chain_list) > 1) or (c_idx % 2 == 1 and 'bot' not in first_st.comp_id.lower())
                if 'bot' in first_st.comp_id.lower() or 'sis' in first_st.comp_id.lower():
                    is_top = False

                # 初始 Y 位置 (紧贴主干边缘)
                # 寻找该节点处主干微带半宽
                w_main_at_node = 3.0
                for tl in main_tls:
                    if node in tl.nets:
                        w_main_at_node = tl.params.get('W', 3.0)
                        break

                cur_lay_y = (w_main_at_node / 2.0) if is_top else (-w_main_at_node / 2.0)

                for st_idx, st in enumerate(chain):
                    st_w = st.params.get('W', 1.0)
                    st_l = st.params.get('L', 4.0)
                    if is_top:
                        ax.add_patch(patches.Rectangle((st_x - st_w/2.0, cur_lay_y), st_w, st_l, fc='#ED8936', ec='#9C4221', lw=1.2, zorder=3))
                        ax.text(st_x + st_w/2.0 + 0.3, cur_lay_y + st_l/2.0, f"{st.comp_id}\n({st_w:.2f}x{st_l:.2f})", ha='left', va='center', fontsize=5.8, color='#4E342E', fontweight='bold')
                        cur_lay_y += st_l
                    else:
                        ax.add_patch(patches.Rectangle((st_x - st_w/2.0, cur_lay_y - st_l), st_w, st_l, fc='#ED8936', ec='#9C4221', lw=1.2, zorder=3))
                        ax.text(st_x + st_w/2.0 + 0.3, cur_lay_y - st_l/2.0, f"{st.comp_id}\n({st_w:.2f}x{st_l:.2f})", ha='left', va='center', fontsize=5.8, color='#4E342E', fontweight='bold')
                        cur_lay_y -= st_l

                # 开路标注
                if is_top:
                    ax.text(st_x, cur_lay_y + 0.3, f"{chain[-1].comp_id} (Top开路)", ha='center', va='bottom', fontsize=6.0, color='#D32F2F', fontweight='bold')
                else:
                    ax.text(st_x, cur_lay_y - 0.3, f"{chain[-1].comp_id} (Bot开路)", ha='center', va='top', fontsize=6.0, color='#D32F2F', fontweight='bold')

        # 5. 偏置支路物理铜皮
        if is_output and bias_tls:
            # 输出三端口偏置线：从 Drain 接口向上阶梯展开
            b_x = pad_len
            b_y = w_first / 2.0
            lay_bias_y = {bias_nodes[0]: b_y} if bias_nodes else {}

            for b_idx, b_tl in enumerate(bias_tls):
                bw = b_tl.params.get('W', 1.0)
                bl = b_tl.params.get('L', 3.0)
                ax.add_patch(patches.Rectangle((b_x - bw/2.0, b_y), bw, bl, fc='#C88A58', ec='#5D4037', lw=1.2, zorder=3))
                ax.text(b_x - bw/2.0 - 0.3, b_y + bl/2.0, f"{b_tl.comp_id}\n({bw:.2f}x{bl:.2f})", ha='right', va='center', fontsize=6.0, color='#4E342E', fontweight='bold')
                b_y += bl
                if b_idx + 1 < len(bias_nodes):
                    lay_bias_y[bias_nodes[b_idx + 1]] = b_y

            # 偏置线上的谐波陷阱 (如 TL_trap_8 水平向右展开)
            for b_node, b_stubs in bias_stubs.items():
                if not b_stubs:
                    continue
                tr_y = lay_bias_y.get(b_node, b_y - 3.0)
                for tr in b_stubs:
                    tr_w = tr.params.get('W', 0.8)
                    tr_l = tr.params.get('L', 4.5)
                    ax.add_patch(patches.Rectangle((b_x + 0.5, tr_y - tr_w/2.0), tr_l, tr_w, fc='#ED8936', ec='#9C4221', lw=1.2, zorder=3))
                    ax.text(b_x + 0.5 + tr_l + 0.3, tr_y, f"{tr.comp_id}\n(Bias Trap)", ha='left', va='center', fontsize=6.5, color='#D32F2F', fontweight='bold')

            # VDD 供电焊盘 (Port 3, 橙色铜箔)
            vdd_w, vdd_h = 2.0, 1.5
            ax.add_patch(patches.Rectangle((b_x - vdd_w/2.0, b_y), vdd_w, vdd_h, fc='#FF9800', ec='#E65100', lw=1.2))
            ax.text(b_x, b_y + vdd_h + 0.3, "Port 3 (VDD +28V)", ha='center', va='bottom', fontsize=7.5, fontweight='bold', color='#C2185B')

            # C_Bypass (0402 贴片电容) 与接地过孔
            cb_x = b_x + 2.0
            cb_y = b_y
            ax.add_patch(patches.Rectangle((cb_x, cb_y), 1.6, 1.0, fc='#FFF59D', ec='#F57F17', lw=1.2))
            ax.text(cb_x + 0.8, cb_y - 0.3, "C_Bypass\nGRM1555C1H150GA01\n(15pF 0402)", ha='center', va='top', fontsize=5.8, fontweight='bold', color='#E65100')
            ax.plot([b_x + vdd_w/2.0, cb_x], [cb_y + 0.5, cb_y + 0.5], color='#E65100', lw=2.0)

            # GND 接地过孔
            via_x = cb_x + 2.4
            ax.add_patch(patches.Circle((via_x, cb_y + 0.5), 0.55, fc='#CFD8DC', ec='#37474F', lw=1.2))
            ax.add_patch(patches.Circle((via_x, cb_y + 0.5), 0.22, fc='#263238', ec='#000000', lw=0.8))
            ax.plot([cb_x + 1.6, via_x - 0.55], [cb_y + 0.5, cb_y + 0.5], color='#37474F', lw=2.0)
            ax.text(via_x, cb_y + 1.3, "GND Via", ha='center', va='bottom', fontsize=7.0, color='#37474F', fontweight='bold')

        elif not is_output and bias_tls:
            # 输入二端口：Gate 偏置线向上延伸
            b_tl = bias_tls[0]
            bw = b_tl.params.get('W', 0.56)
            bl = b_tl.params.get('L', 17.9)
            b_x = lay_curr_x - pad_len - 0.5
            b_y = w_last / 2.0
            ax.add_patch(patches.Rectangle((b_x - bw/2.0, b_y), bw, bl, fc='#C88A58', ec='#5D4037', lw=1.2, zorder=3))
            ax.text(b_x + bw/2.0 + 0.4, b_y + bl/2.0, f"{b_tl.comp_id} (λ/4)\nW={bw:.2f}\nL={bl:.2f}", ha='left', va='center', fontsize=6.5, color='#4E342E', fontweight='bold')
            # VGS 焊盘与射频旁路接地
            vgs_y = b_y + bl
            ax.add_patch(patches.Rectangle((b_x - 1.0, vgs_y), 2.0, 1.2, fc='#AB47BC', ec='#6A1B9A', lw=1.2))
            ax.text(b_x, vgs_y + 1.4, "VGS (-2.7V DC)", ha='center', va='bottom', fontsize=7.5, fontweight='bold', color='#6A1B9A')

        # 比例标尺: 5.0 mm
        scale_x0, scale_y0 = 20.0, -11.5
        ax.plot([scale_x0, scale_x0 + 5.0], [scale_y0, scale_y0], color='#212121', lw=3.0)
        ax.plot([scale_x0, scale_x0], [scale_y0 - 0.4, scale_y0 + 0.4], color='#212121', lw=2.0)
        ax.plot([scale_x0 + 5.0, scale_x0 + 5.0], [scale_y0 - 0.4, scale_y0 + 0.4], color='#212121', lw=2.0)
        ax.text(scale_x0 + 2.5, scale_y0 + 0.6, "比例标尺: 5.0 mm", ha='center', va='bottom', fontsize=8.5, fontweight='bold', color='#212121')

        ax.set_xlim(-3.0, 32.5)
        ax.set_ylim(-14.5, 25.5)

    # =========================================================================
    # 辅助绘图元件
    # =========================================================================
    def _draw_capacitor_symbol(self, ax, cx, cy, name, c_val, orientation='horizontal'):
        plate_len = 0.7
        gap = 0.25
        pn_label = "GRM1555C1H150GA01\n(15pF 0402)" if abs(c_val - 15.0) < 0.1 else f"({c_val:.1f}pF 0402)"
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
        ax.text(x0 + 0.3, y0 + 1.1, "MSUB: Rogers 4350B", fontsize=8.5, fontweight='bold', color='#37474F')
        ax.text(x0 + 0.3, y0 + 0.35, "H=0.762mm, Er=3.66, Mur=1.0\nCond=5.813e7, T=0.035mm, TanD=0.0037",
                fontsize=7.2, color='#546E7A')

    def _draw_resistor_symbol(self, ax, cx, cy, name, r_val, orientation='horizontal'):
        rw = 1.0
        rh = 0.4
        pn_label = f"({r_val:.1f}Ω 0402)"
        if orientation == 'horizontal':
            ax.add_patch(patches.Rectangle((cx - rw/2.0, cy - rh/2.0), rw, rh, fc='#E0F2F1', ec='#00695C', lw=1.5, zorder=4))
            ax.text(cx, cy + rh/2.0 + 0.25, f"{name}", ha='center', va='bottom', fontsize=8.0, fontweight='bold', color='#263238')
            ax.text(cx, cy - rh/2.0 - 0.25, pn_label, ha='center', va='top', fontsize=6.5, color='#00695C', fontweight='bold')
        else:
            ax.add_patch(patches.Rectangle((cx - rh/2.0, cy - rw/2.0), rh, rw, fc='#E0F2F1', ec='#00695C', lw=1.5, zorder=4))
            ax.text(cx + rh/2.0 + 0.3, cy, f"{name}\n{pn_label}", ha='left', va='center', fontsize=6.5, color='#00695C', fontweight='bold')

    def _draw_parallel_rc_symbol(self, ax, x_in, x_out, cy, r_comp, c_comp):
        """绘制并联 RC 稳定网络 (上路 C_Stab, 下路 R_Stab，严格正交走线并紧密连接端子)"""
        cx = (x_in + x_out) / 2.0
        h_offset = 1.35  # 加大上下分支垂直间距，提供充足排版留白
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
        ax.text(cx, cy + h_offset + plate_len/2.0 + 0.25, f"{c_name}\nGRM1555C1H150GA01\n(15pF 0402)", 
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

        for idx, tl in enumerate(main_tls):
            next_x = curr_x + seg_len
            cx = (curr_x + next_x) / 2.0
            w = tl.params.get('W', 1.6)
            l = tl.params.get('L', 3.0)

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
                bl = b_tl.params.get('L', 4.0)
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
            self._draw_port_symbol(ax, tee_x, p3_y, "Port 3", "Port 3\n-2.7V VGS 栅偏置源\n(直流馈电, 交流地)", '#8E24AA', 'top')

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
        p2_label = "Port 2\nGate (管芯栅极)\nCGH40010F Z_gate=3.15Ω"
        self._draw_port_symbol(ax, p2_x, 3.2, "Port 2", p2_label, '#E65100', 'right')

        # 左下角 MSUB 基板卡
        self._draw_msub_box(ax, -0.6, -3.2)
        ax.set_xlim(-1.2, 18.5)
        ax.set_ylim(-3.8, 11.5)

    def _render_input_layout_view(self, ax: plt.Axes, topo: Dict[str, Any]):
        """专用: 阶段二 Source–Gate–VGS 栅极输入三端口物理版图几何视角"""
        main_tls = topo['main_tls']
        bias_tls = topo['bias_tls']
        c_block = topo.get('c_block')
        c_bypass = topo.get('c_bypass')
        r_stab = topo.get('r_stab')
        c_stab = topo.get('c_stab')

        # 浅色边框与基板背景
        rect_border = patches.FancyBboxPatch((-2.5, -14.0), 34.5, 39.5, boxstyle="round,pad=0.2",
                                             ec='#CFD8DC', fc='#FFFFFF', lw=1.2)
        ax.add_patch(rect_border)
        ax.text(-0.8, 24.2, "View (b) 微带物理版图 (Physical Layout View, 真实微带几何尺度)",
                fontsize=11.5, fontweight='bold', color='#263238', ha='left', va='top')

        sub_box = patches.Rectangle((-1.8, -13.2), 33.0, 36.5, fc='#FFFDE7', ec='#FFB300', lw=1.5, linestyle='--')
        ax.add_patch(sub_box)
        ax.text(-1.0, -12.5, "介质基板: Rogers 4350B (Er=3.66, H=0.762mm, T=35μm Cu)", fontsize=9, color='#B78103', fontweight='bold')

        # 1. Port 1 焊盘 (50Ω 射频输入)
        pad_len = 1.2
        w_p1 = 3.2
        lay_curr_x = 0.0
        ax.add_patch(patches.Rectangle((lay_curr_x, -w_p1/2.0), pad_len, w_p1, fc='#0288D1', ec='#01579B', lw=1.5))
        ax.text(lay_curr_x - 0.4, 0, "Port 1\n(Source)", ha='right', va='center', fontsize=8.5, fontweight='bold', color='#0288D1')
        lay_curr_x += pad_len

        # 2. C_Block_In 隔直电容贴片
        c_len = 1.6
        c_name = c_block.comp_id if c_block else "C_Block_In"
        ax.add_patch(patches.Rectangle((lay_curr_x, -0.8/2.0), c_len, 0.8, fc='#FFF59D', ec='#F57F17', lw=1.2, zorder=4))
        ax.text(lay_curr_x + c_len/2.0, w_p1/2.0 + 0.6, f"{c_name}\n(15pF 0402)", ha='center', va='bottom', fontsize=5.8, fontweight='bold', color='#E65100', zorder=5)
        ax.plot([lay_curr_x + c_len/2.0, lay_curr_x + c_len/2.0], [0.4, w_p1/2.0 + 0.5], color='#E65100', lw=0.8, linestyle=':')
        lay_curr_x += c_len

        # 3. 主干串联等Q级联微带线
        for idx, tl in enumerate(main_tls):
            w = tl.params.get('W', 2.0)
            l = tl.params.get('L', 3.0)
            ax.add_patch(patches.Rectangle((lay_curr_x, -w/2.0), l, w, fc='#D77A23', ec='#7A3906', lw=1.2, zorder=4))
            cx = lay_curr_x + l/2.0
            if l < 2.2:
                side_top = (idx % 2 == 0)
                ty = (w/2.0 + 0.8) if side_top else (-w/2.0 - 0.8)
                va = 'bottom' if side_top else 'top'
                ax.plot([cx, cx], [w/2.0 if side_top else -w/2.0, ty], color='#8D6E63', lw=0.9, linestyle=':')
                ax.text(cx, ty, f"{tl.comp_id}\n({w:.2f}x{l:.2f})", ha='center', va=va, fontsize=5.8, fontweight='bold', color='#4E342E', zorder=6)
            else:
                ax.text(cx, 0, f"{tl.comp_id}\nW={w:.2f}\nL={l:.2f}", ha='center', va='center', fontsize=6.3, fontweight='bold', color='#FFFFFF', zorder=5)
            lay_curr_x += l

        # lay_curr_x 此时处于 net_net_tee11 (栅端汇聚点)
        tee_lay_x = lay_curr_x
        w_main = main_tls[-1].params.get('W', 14.5) if main_tls else 14.5

        # 4. 向上垂直引出低通偏置支路
        if bias_tls:
            b_x = tee_lay_x - 0.3
            b_y = w_main / 2.0
            for b_idx, b_tl in enumerate(bias_tls):
                bw = b_tl.params.get('W', 1.0)
                bl = b_tl.params.get('L', 3.0)
                ax.add_patch(patches.Rectangle((b_x - bw/2.0, b_y), bw, bl, fc='#C88A58', ec='#5D4037', lw=1.2, zorder=3))
                ax.text(b_x - bw/2.0 - 0.3, b_y + bl/2.0, f"{b_tl.comp_id}\n({bw:.2f}x{bl:.2f})", ha='right', va='center', fontsize=6.0, color='#4E342E', fontweight='bold')
                b_y += bl

            # VGS 供电焊盘 (Port 3, 紫色铜箔)
            vgs_w, vgs_h = 2.0, 1.5
            ax.add_patch(patches.Rectangle((b_x - vgs_w/2.0, b_y), vgs_w, vgs_h, fc='#AB47BC', ec='#6A1B9A', lw=1.2))
            ax.text(b_x, b_y + vgs_h + 0.3, "Port 3 (VGS -2.7V)", ha='center', va='bottom', fontsize=7.5, fontweight='bold', color='#6A1B9A')

            # C_Bypass_Gate 与接地过孔
            cb_x = b_x + 2.0
            cb_y = b_y
            ax.add_patch(patches.Rectangle((cb_x, cb_y), 1.6, 1.0, fc='#FFF59D', ec='#F57F17', lw=1.2))
            byp_name = c_bypass.comp_id if c_bypass else "C_Bypass_Gate"
            ax.text(cb_x + 0.8, cb_y - 0.3, f"{byp_name}\nGRM1555C1H150GA01\n(15pF 0402)", ha='center', va='top', fontsize=5.8, fontweight='bold', color='#E65100')
            ax.plot([b_x + vgs_w/2.0, cb_x], [cb_y + 0.5, cb_y + 0.5], color='#AB47BC', lw=2.0)

            # GND 接地过孔
            via_x = cb_x + 2.8
            ax.add_patch(patches.Circle((via_x, cb_y + 0.5), 0.55, fc='#CFD8DC', ec='#37474F', lw=1.2))
            ax.add_patch(patches.Circle((via_x, cb_y + 0.5), 0.22, fc='#263238', ec='#000000', lw=0.8))
            ax.plot([cb_x + 1.6, via_x - 0.55], [cb_y + 0.5, cb_y + 0.5], color='#37474F', lw=2.0)
            ax.text(via_x, cb_y + 1.3, "GND Via", ha='center', va='bottom', fontsize=7.0, color='#37474F', fontweight='bold')

        # 5. 向右 R_Stab // C_Stab 稳定网络铜皮与元件
        rc_w = 2.4
        c_stab_val = c_stab.params.get('C', 15.0) if c_stab else 15.0
        r_stab_val = r_stab.params.get('R', 3.0) if r_stab else 3.0
        # 上路 C_Stab (0402)
        ax.add_patch(patches.Rectangle((tee_lay_x + 0.3, 0.4), 1.6, 0.9, fc='#FFF59D', ec='#F57F17', lw=1.2, zorder=5))
        ax.text(tee_lay_x + 1.1, 0.85, f"C_Stab\n({c_stab_val:.1f}pF 0402)", ha='center', va='center', fontsize=5.8, fontweight='bold', color='#E65100', zorder=6)
        # 下路 R_Stab (0402)
        ax.add_patch(patches.Rectangle((tee_lay_x + 0.3, -1.3), 1.6, 0.9, fc='#E0F2F1', ec='#00695C', lw=1.2, zorder=5))
        ax.text(tee_lay_x + 1.1, -0.85, f"R_Stab\n({r_stab_val:.1f}Ω 0402)", ha='center', va='center', fontsize=5.8, fontweight='bold', color='#00695C', zorder=6)
        # 连接引线铜皮
        ax.plot([tee_lay_x, tee_lay_x + 0.3], [0.85, 0.85], color='#D77A23', lw=3.0)
        ax.plot([tee_lay_x, tee_lay_x + 0.3], [-0.85, -0.85], color='#D77A23', lw=3.0)
        ax.plot([tee_lay_x + 1.9, tee_lay_x + 2.4], [0.85, 0.85], color='#D77A23', lw=3.0)
        ax.plot([tee_lay_x + 1.9, tee_lay_x + 2.4], [-0.85, -0.85], color='#D77A23', lw=3.0)
        lay_curr_x += rc_w + 0.3

        # 6. Port 2 (Gate) 焊盘 (橙色，接入晶体管栅极)
        w_gate = 4.0
        ax.add_patch(patches.Rectangle((lay_curr_x, -w_gate/2.0), pad_len, w_gate, fc='#E65100', ec='#BF360C', lw=1.5))
        ax.text(lay_curr_x + pad_len + 0.4, 0, "Port 2\n(Gate)", ha='left', va='center', fontsize=8.5, fontweight='bold', color='#E65100')

        # 比例标尺: 5.0 mm
        scale_x0, scale_y0 = 20.0, -11.5
        ax.plot([scale_x0, scale_x0 + 5.0], [scale_y0, scale_y0], color='#212121', lw=3.0)
        ax.plot([scale_x0, scale_x0], [scale_y0 - 0.4, scale_y0 + 0.4], color='#212121', lw=2.0)
        ax.plot([scale_x0 + 5.0, scale_x0 + 5.0], [scale_y0 - 0.4, scale_y0 + 0.4], color='#212121', lw=2.0)
        ax.text(scale_x0 + 2.5, scale_y0 + 0.6, "比例标尺: 5.0 mm", ha='center', va='bottom', fontsize=8.5, fontweight='bold', color='#212121')

        ax.set_xlim(-3.0, 32.5)
        ax.set_ylim(-14.5, 25.5)
