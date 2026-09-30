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
        2. 偏置通路 (Bias Path: P1 -> P3 或 P2 -> GND)
        3. 支节挂载 (Stubs: 挂载在主干节点还是偏置通路节点，是否为对称双支节)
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
                    elif 'VDD' in cid or 'P3' in cid:
                        num = 3
                    else:
                        num = len(ports) + 1
                ports[f"P{num}"] = (c.nets[0], c.params.get('Z0', 50.0))

        p1_node = ports.get('P1', ('N_P1', 50.0))[0]
        p2_node = ports.get('P2', ('N_P2', 50.0))[0]
        p3_node = ports.get('P3', (None, 50.0))[0]

        is_3port = (p3_node is not None) or any('vdd' in n.lower() or 'p3' in n.lower() for c in components for n in c.nets)
        if is_3port and not p3_node:
            p3_node = 'N_P3'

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
        if is_3port:
            bias_path = self._find_bfs_path(adj, p1_node, p3_node)
            if bias_path:
                bias_comps = [step[1] for step in bias_path[1:] if step[1] not in main_comps]
                bias_nodes = [step[0] for step in bias_path]
        else:
            # 2端口输入网络: 栅偏置线连接 Gate (P2) 到 GND
            for c in components:
                if c.comp_type == 'TL' and ('bias' in c.comp_id.lower() or '0' in c.nets):
                    bias_comps.append(c)

        accounted = set(main_comps) | set(bias_comps)
        stubs = []
        c_block = None
        c_bypass = None

        for c in components:
            if c.comp_type == 'Port':
                continue
            if c.comp_type == 'C':
                if c in main_comps or (not is_3port and 'block' in c.comp_id.lower()):
                    c_block = c
                elif '0' in c.nets or 'bypass' in c.comp_id.lower() or (p3_node and p3_node in c.nets):
                    c_bypass = c
                else:
                    c_block = c
            elif c.comp_type == 'TL':
                if c not in accounted:
                    stubs.append(c)

        # 3. 支节挂载节点归属
        main_stubs: Dict[str, List[CircuitComponentData]] = {node: [] for node in main_nodes}
        bias_stubs: Dict[str, List[CircuitComponentData]] = {node: [] for node in bias_nodes}
        unassigned_stubs = []

        for st in stubs:
            assigned = False
            for n in st.nets:
                if n in main_stubs:
                    main_stubs[n].append(st)
                    assigned = True
                    break
            if not assigned:
                for n in st.nets:
                    if n in bias_stubs:
                        bias_stubs[n].append(st)
                        assigned = True
                        break
            if not assigned:
                unassigned_stubs.append(st)

        main_tls = [c for c in main_comps if c.comp_type == 'TL']
        bias_tls = [c for c in bias_comps if c.comp_type == 'TL']

        return {
            'is_3port': is_3port,
            'p1_node': p1_node,
            'p2_node': p2_node,
            'p3_node': p3_node,
            'main_tls': main_tls,
            'main_nodes': main_nodes,
            'bias_tls': bias_tls,
            'bias_nodes': bias_nodes,
            'c_block': c_block,
            'c_bypass': c_bypass,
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
        is_output = topo['is_3port']

        fig = plt.figure(figsize=(18, 9.6), dpi=self.dpi)
        fig.patch.set_facecolor('#F8F9FA')

        # 顶部全局标题栏
        if is_output:
            main_title = "可生长不规则 Drain–RF–VDD 漏极输出网络 —— 最优拓扑与物理版图"
            sub_title = f"电路标识: {circuit_name}  |  状态: {generation_info}  |  器件: CGH40010F Drain (28V)  |  基板: Rogers 4350B"
        else:
            main_title = "源–栅宽带自适应输入匹配网络 —— 最优拓扑与物理版图"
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
            # 严禁在此写死元件根数 / PAE 数值 / 版本号: 这类描述一旦写死必然随训练过期
            # (旧实现曾残留 "8 根微带 | 加权PAE=61.45%" 之类过期标签)。调用方应显式传入
            # 自适应生成的 generation_info; 未传时只给不含量化值的通用描述。
            if "best_3port" in netlist_path:
                generation_info = "输出三端口最优个体"
            elif "best_input" in netlist_path:
                generation_info = "输入二端口最优个体"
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

    # =========================================================================
    # 视角 A: 原理图符号视角 (自适应 3 端口输出 vs 2 端口输入)
    # =========================================================================
    def _render_schematic_view(self, ax: plt.Axes, topo: Dict[str, Any]):
        ax.set_facecolor('#FFFFFF')
        ax.axis('off')

        is_output = topo['is_3port']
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

            # 标注 W 与 L
            lbl_y = 3.2 + b_h/2 + 0.15 if idx % 2 == 0 else 3.2 - b_h/2 - 0.15
            va = 'bottom' if idx % 2 == 0 else 'top'
            ax.text(cx, lbl_y, f"{tl.comp_id}\nW={w:.2f}\nL={l:.2f}", ha='center', va=va, fontsize=7.0, fontweight='bold', color='#0277BD')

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

        # --- 主干支节 (Stubs on Main Path) ---
        for node, st_list in main_stubs.items():
            if not st_list:
                continue
            jx = node_coords.get(node, feed_x + 2.0)
            for s_idx, st in enumerate(st_list):
                st_w = st.params.get('W', 1.0)
                st_l = st.params.get('L', 4.0)
                # 对称双支节判断: top vs bot
                is_top = 'top' in st.comp_id.lower() or (s_idx == 0 and len(st_list) > 1) or (s_idx % 2 == 1 and 'bot' not in st.comp_id.lower())
                if 'bot' in st.comp_id.lower():
                    is_top = False

                box_w = 0.65
                box_h = 1.30
                if is_top:
                    cy = 5.2
                    ax.plot([jx, jx], [3.2, cy - box_h/2], color='#37474F', lw=2.0)
                    ax.add_patch(patches.Rectangle((jx - box_w/2, cy - box_h/2), box_w, box_h, fc='#FFF3E0', ec='#E65100', lw=1.2, zorder=4))
                    ax.text(jx + box_w/2 + 0.15, cy, f"{st.comp_id}\nW={st_w:.2f}\nL={st_l:.2f}", ha='left', va='center', fontsize=6.5, fontweight='bold', color='#E65100')
                    ax.plot([jx, jx], [cy + box_h/2, cy + 1.2], color='#37474F', lw=2.0)
                    ax.plot(jx, cy + 1.2, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5)
                    ax.text(jx, cy + 1.45, "开路(Top)", ha='center', va='bottom', fontsize=7.0, color='#D32F2F')
                else:
                    cy = 1.2
                    ax.plot([jx, jx], [3.2, cy + box_h/2], color='#37474F', lw=2.0)
                    ax.add_patch(patches.Rectangle((jx - box_w/2, cy - box_h/2), box_w, box_h, fc='#FFF3E0', ec='#E65100', lw=1.2, zorder=4))
                    ax.text(jx + box_w/2 + 0.15, cy, f"{st.comp_id}\nW={st_w:.2f}\nL={st_l:.2f}", ha='left', va='center', fontsize=6.5, fontweight='bold', color='#E65100')
                    ax.plot([jx, jx], [cy - box_h/2, cy - 1.2], color='#37474F', lw=2.0)
                    ax.plot(jx, cy - 1.2, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5)
                    ax.text(jx, cy - 1.45, "开路(Bot)", ha='center', va='top', fontsize=7.0, color='#D32F2F')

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

        is_output = topo['is_3port']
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
            ax.text(lay_curr_x + c_len/2.0, 0, f"{c_block.comp_id}\n(15pF)", ha='center', va='center', fontsize=6.5, fontweight='bold', color='#E65100', zorder=5)
            lay_curr_x += c_len

        w_last = main_tls[-1].params.get('W', 2.0) if main_tls else 2.0
        p2_col = '#388E3C' if is_output else '#E65100'
        ax.add_patch(patches.Rectangle((lay_curr_x, -w_last/2.0), pad_len, w_last, fc=p2_col, ec='#1B5E20' if is_output else '#BF360C', lw=1.5))
        ax.text(lay_curr_x + pad_len + 0.4, 0, f"Port 2\n({'RF Out' if is_output else 'Gate'})", ha='left', va='center', fontsize=8.5, fontweight='bold', color=p2_col)

        # 4. 主干支节 (Stubs on Main Path)
        for node, st_list in main_stubs.items():
            if not st_list:
                continue
            st_x = lay_node_x.get(node, 5.0)
            for s_idx, st in enumerate(st_list):
                st_w = st.params.get('W', 1.0)
                st_l = st.params.get('L', 4.0)
                is_top = 'top' in st.comp_id.lower() or (s_idx == 0 and len(st_list) > 1) or (s_idx % 2 == 1 and 'bot' not in st.comp_id.lower())
                if 'bot' in st.comp_id.lower():
                    is_top = False

                if is_top:
                    ax.add_patch(patches.Rectangle((st_x - st_w/2.0, 1.5), st_w, st_l, fc='#ED8936', ec='#9C4221', lw=1.2, zorder=3))
                    ax.text(st_x, 1.5 + st_l + 0.3, f"{st.comp_id}\n(Top 开路)", ha='center', va='bottom', fontsize=6.0, color='#D32F2F', fontweight='bold')
                else:
                    ax.add_patch(patches.Rectangle((st_x - st_w/2.0, -1.5 - st_l), st_w, st_l, fc='#ED8936', ec='#9C4221', lw=1.2, zorder=3))
                    ax.text(st_x, -1.5 - st_l - 0.3, f"{st.comp_id}\n(Bot 开路)", ha='center', va='top', fontsize=6.0, color='#D32F2F', fontweight='bold')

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
            ax.text(cb_x + 0.8, cb_y - 0.3, "C_Bypass (15pF)", ha='center', va='top', fontsize=6.8, fontweight='bold', color='#E65100')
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
        if orientation == 'horizontal':
            ax.plot([cx - gap/2.0, cx - gap/2.0], [cy - plate_len/2.0, cy + plate_len/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.plot([cx + gap/2.0, cx + gap/2.0], [cy - plate_len/2.0, cy + plate_len/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.text(cx, cy + plate_len/2.0 + 0.25, f"{name}", ha='center', va='bottom', fontsize=8.0, fontweight='bold', color='#263238')
            ax.text(cx, cy - plate_len/2.0 - 0.25, f"{c_val:.1f}pF", ha='center', va='top', fontsize=7.5, color='#0277BD', fontweight='bold')
        else:
            ax.plot([cx - plate_len/2.0, cx + plate_len/2.0], [cy + gap/2.0, cy + gap/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.plot([cx - plate_len/2.0, cx + plate_len/2.0], [cy - gap/2.0, cy - gap/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.text(cx + plate_len/2.0 + 0.3, cy, f"{name}\n{c_val:.1f}pF", ha='left', va='center', fontsize=7.5, color='#0277BD', fontweight='bold')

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
