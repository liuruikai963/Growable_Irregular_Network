# -*- coding: utf-8 -*-
"""
Circuit Schematic & Layout Renderer (最优电路原理图与物理版图一体化渲染器)
项目负责人: 柳锐凯
功能定位:
  1. 解析 CircuitGraph 或 ADS .net 网表文件;
  2. 自动化电气拓扑路由与引脚几何计算;
  3. 双视角一体化渲染 (300 DPI 出版级):
     - View A: 原理图符号图 (Schematic View, 对标导师 ADS 原理图规范与配色)
     - View B: 物理几何版图俯视图 (Physical Layout View, 真实微带尺度比例与铜箔形态)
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
from matplotlib.path import Path
import numpy as np
from cstl_contour import CSTLSection, CSTLMacroMicroSynthesizer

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
    微波三端口电路原理图与物理版图一体化渲染引擎
    """
    def __init__(self, dpi: int = 300):
        self.dpi = dpi

    @staticmethod
    def parse_netlist_file(netlist_path: str) -> Tuple[List[CircuitComponentData], str]:
        """从 .net 网表文件解析元器件与网络连接"""
        if not os.path.exists(netlist_path):
            raise FileNotFoundError(f"网表文件不存在: {netlist_path}")

        components: List[CircuitComponentData] = []
        circuit_name = "Evolved_Drain_Network"

        with open(netlist_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()

        for line in lines:
            line_str = line.strip()
            if not line_str or line_str.startswith(';') or line_str.startswith('#'):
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
        circuit_name = getattr(graph, 'graph_id', 'Evolved_3Port_Circuit')

        for c_id, comp in graph.components.items():
            nets = graph.comp_to_nets.get(c_id, [])
            c_type = comp.comp_type
            params = dict(comp.params) if comp.params else {}
            components.append(CircuitComponentData(c_id, c_type, params, nets))

        return components, circuit_name

    def render_from_netlist_file(
        self,
        netlist_path: str,
        save_path: str,
        generation_info: str = "世代最优收敛个体 (Pin=33dBm, PAE=70.89%, Pout=43.39dBm)"
    ) -> str:
        """从网表文件直接解析并渲染一体化图纸"""
        components, circuit_name = self.parse_netlist_file(netlist_path)
        return self.render(components, save_path, circuit_name=circuit_name, generation_info=generation_info)

    def render(
        self,
        components: List[CircuitComponentData],
        save_path: str,
        circuit_name: str = "Proposed_Dual_Fidelity_Network",
        generation_info: str = "世代最优收敛个体 (Pin=33dBm, PAE=70.89%, Pout=43.39dBm, Gain=10.39dB)"
    ) -> str:
        """
        核心渲染主函数: 绘制原理图 + 物理版图双视角一体化面板
        """
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)

        fig = plt.figure(figsize=(17, 9.5), dpi=self.dpi)
        fig.patch.set_facecolor('#F8F9FA')

        # 顶部全局标题栏
        fig.text(0.5, 0.965, f"可生长不规则 Drain–RF–VDD 匹配网络 —— 最优拓扑与结构图",
                 ha='center', va='top', fontsize=16, fontweight='bold', color='#1A237E')
        fig.text(0.5, 0.932, f"电路标识: {circuit_name}  |  状态: {generation_info}  |  基板: Rogers 4350B (H=0.762mm, Er=3.66)",
                 ha='center', va='top', fontsize=10.5, color='#455A64')

        # 划分子图: 左侧为原理图 (Schematic View), 右侧为物理版图 (Physical Layout View)
        ax_sch = fig.add_axes([0.04, 0.08, 0.48, 0.81])
        ax_lay = fig.add_axes([0.56, 0.08, 0.41, 0.81])

        # 1. 渲染原理图视角
        self._render_schematic_view(ax_sch, components)

        # 2. 渲染物理版图视角
        self._render_layout_view(ax_lay, components)

        plt.savefig(save_path, dpi=self.dpi, facecolor=fig.get_facecolor(), edgecolor='none', bbox_inches='tight')
        plt.close(fig)
        return save_path

    def render_from_file(self, netlist_path: str, save_path: str) -> str:
        """从网表文件一键渲染"""
        comps, name = self.parse_netlist_file(netlist_path)
        return self.render(comps, save_path, circuit_name=name)

    def render_from_graph(self, graph, save_path: str) -> str:
        """从 CircuitGraph 内存对象一键渲染"""
        comps, name = self.extract_from_graph(graph)
        return self.render(comps, save_path, circuit_name=name)

    # =========================================================================
    def _analyze_topology(self, components: List[CircuitComponentData]):
        """精确解析三端口拓扑的主干路径与支节挂载节点"""
        tl_bias = None
        c_block = None
        c_bypass = None
        other_tls = []

        for c in components:
            cid_low = c.comp_id.lower()
            if c.comp_type == 'TL':
                if 'bias' in cid_low or any('n_p3' in n.lower() for n in c.nets):
                    tl_bias = c
                else:
                    other_tls.append(c)
            elif c.comp_type == 'C':
                if 'bypass' in cid_low or ('0' in c.nets and any('n_p3' in n.lower() for n in c.nets)):
                    c_bypass = c
                else:
                    c_block = c

        # 区分 series TL 与 shunt stub TL
        stubs = []
        series_tls = []
        for tl in other_tls:
            cid_low = tl.comp_id.lower()
            if any('open' in n.lower() for n in tl.nets) or 'stub' in cid_low or 'trap' in cid_low:
                stubs.append(tl)
            else:
                series_tls.append(tl)

        # 排序主干串联微带线 (从 N_P1 开始串联到 c_block)
        curr_net = 'N_P1'
        main_series_tls = []
        remaining = list(series_tls)
        while remaining:
            matched = False
            for i, tl in enumerate(remaining):
                if curr_net in tl.nets:
                    main_series_tls.append(tl)
                    curr_net = tl.nets[1] if tl.nets[0] == curr_net else tl.nets[0]
                    remaining.pop(i)
                    matched = True
                    break
            if not matched:
                main_series_tls.extend(remaining)
                break

        # 提取主干各节点链
        node_chain = ['N_P1']
        curr_net = 'N_P1'
        for tl in main_series_tls:
            next_net = tl.nets[1] if tl.nets[0] == curr_net else tl.nets[0]
            node_chain.append(next_net)
            curr_net = next_net

        # 将每个 stub 分配到具体的主干节点
        node_stubs = {node: [] for node in node_chain}
        for st in stubs:
            assigned = False
            for node in node_chain:
                if node in st.nets:
                    node_stubs[node].append(st)
                    assigned = True
                    break
            if not assigned:
                node_stubs[node_chain[-1]].append(st)

        return tl_bias, c_block, c_bypass, main_series_tls, node_chain, node_stubs

    # =========================================================================
    # 视角 A: 原理图符号视角 (支持多节级联主干 + 准确节点支节 + 直流偏置)
    # =========================================================================
    def _render_schematic_view(self, ax: plt.Axes, components: List[CircuitComponentData]):
        ax.set_facecolor('#FFFFFF')
        ax.axis('off')

        tl_bias, c_block, c_bypass, main_series_tls, node_chain, node_stubs = self._analyze_topology(components)

        # 浅色边框与标题
        rect_border = patches.FancyBboxPatch((-1.0, -3.2), 17.5, 14.3, boxstyle="round,pad=0.2",
                                             ec='#CFD8DC', fc='#FFFFFF', lw=1.2)
        ax.add_patch(rect_border)
        ax.text(-0.5, 10.5, "View (a) 电路原理图符号拓扑 (Schematic View, ADS 标准规范)",
                fontsize=11.5, fontweight='bold', color='#263238', ha='left', va='top')

        # 坐标定义
        p1_x, p1_y = 0.2, 3.2
        drain_x = 2.0
        self._draw_port_symbol(ax, p1_x, p1_y, "Port 1", "Drain (管芯漏极接口)\nCGH40010F 宽带动态 Z_opt", '#1976D2', 'left')
        ax.plot([p1_x + 0.6, drain_x], [p1_y, 3.2], color='#37474F', lw=2.0)
        ax.plot(drain_x, 3.2, 'o', color='#263238', markersize=6, zorder=5)

        # 偏置支路
        if tl_bias:
            bias_w = tl_bias.params.get('W', 0.698)
            bias_l = tl_bias.params.get('L', 16.18)
            bias_cx, bias_cy = drain_x, 5.2
            self._draw_mlin_symbol(ax, bias_cx, bias_cy, 0.9, 2.2, tl_bias.comp_id, bias_w, bias_l, orientation='vertical')
            ax.plot([drain_x, drain_x], [3.2, bias_cy - 1.1], color='#37474F', lw=2.0)
            ax.plot([drain_x, drain_x], [bias_cy + 1.1, 7.5], color='#37474F', lw=2.0)
            # 偏置线顶端节点 (N_P3 偏置汇聚点)
            bias_top_y = 7.5
            ax.plot(drain_x, bias_top_y, 'o', color='#263238', markersize=6, zorder=5)

            # Port 3 (+28V VDD) 向上垂直正交引出 (消除斜角)
            p3_y = 9.0
            self._draw_port_symbol(ax, drain_x, p3_y, "Port 3", "+28V VDD 偏置源", '#C2185B', 'top')
            ax.plot([drain_x, drain_x], [bias_top_y, p3_y - 0.35], color='#37474F', lw=2.0)

            # C_Bypass 旁路接地支路 (向右水平折出，再垂直向下通过电容极板至接地)
            byp_x = drain_x + 2.2
            byp_cy = 6.6
            c_gap = 0.25
            c_byp_val = c_bypass.params.get('C', 15.0) if c_bypass else 15.0

            # 1. 从偏置汇聚点水平连线至支路折角
            ax.plot([drain_x, byp_x], [bias_top_y, bias_top_y], color='#37474F', lw=2.0)
            # 2. 从折角垂直向下进线至上极板 (完全无缝相接)
            ax.plot([byp_x, byp_x], [bias_top_y, byp_cy + c_gap/2.0], color='#37474F', lw=2.0)
            # 3. 绘制平行板电容 (水平极板，垂直电流方向)
            self._draw_capacitor_symbol(ax, byp_x, byp_cy, "C_Bypass", c_byp_val, orientation='vertical')
            # 4. 从下极板垂直向下出线至接地符 (完全无缝相接)
            gnd_y = 5.5
            ax.plot([byp_x, byp_x], [byp_cy - c_gap/2.0, gnd_y], color='#37474F', lw=2.0)
            # 5. 接地符号
            self._draw_ground_symbol(ax, byp_x, gnd_y)

        # 沿主干依次排列微带线
        n_main = max(1, len(main_series_tls))
        main_span = 8.5
        seg_len = main_span / n_main
        curr_x = drain_x

        node_sch_x = {'N_P1': drain_x}

        for idx, tl in enumerate(main_series_tls):
            next_x = curr_x + seg_len
            cx = (curr_x + next_x) / 2.0
            w = tl.params.get('W', 1.6)
            l = tl.params.get('L', 5.0)
            self._draw_mlin_symbol(ax, cx, 3.2, seg_len * 0.75, 0.9, tl.comp_id, w, l, orientation='horizontal')
            ax.plot([curr_x, cx - (seg_len * 0.75)/2.0], [3.2, 3.2], color='#37474F', lw=2.0)
            ax.plot([cx + (seg_len * 0.75)/2.0, next_x], [3.2, 3.2], color='#37474F', lw=2.0)
            ax.plot(next_x, 3.2, 'o', color='#263238', markersize=5, zorder=5)
            curr_x = next_x
            node_sch_x[node_chain[idx + 1]] = curr_x

        # 在各个主干节点处精确绘制支节 (stubs)
        for node, st_list in node_stubs.items():
            if not st_list:
                continue
            jx = node_sch_x[node]
            for st in st_list:
                st_w = st.params.get('W', 1.2)
                st_l = st.params.get('L', 5.0)
                is_top = 'top' in st.comp_id.lower()
                if is_top:
                    st_cy = 5.8
                    self._draw_mlin_symbol(ax, jx, st_cy, 0.85, 2.0, st.comp_id, st_w, st_l, orientation='vertical')
                    ax.plot([jx, jx], [3.2, st_cy - 1.0], color='#37474F', lw=2.0)
                    ax.plot(jx, st_cy + 1.3, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5)
                    ax.text(jx, st_cy + 1.6, "开路(Top)", fontsize=7.5, color='#D32F2F', ha='center', va='bottom')
                else:
                    st_cy = 0.8
                    self._draw_mlin_symbol(ax, jx, st_cy, 0.85, 2.0, st.comp_id, st_w, st_l, orientation='vertical')
                    ax.plot([jx, jx], [3.2, st_cy + 1.0], color='#37474F', lw=2.0)
                    ax.plot(jx, st_cy - 1.3, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5)
                    ax.text(jx, st_cy - 1.6, "开路(Bot)", fontsize=7.5, color='#D32F2F', ha='center', va='top')

        # 隔直电容与 Port 2 (无缝连线)
        c_blk_val = c_block.params.get('C', 15.0) if c_block else 15.0
        c_blk_cx = curr_x + 1.6
        p_out_x = c_blk_cx + 1.8
        c_gap = 0.25
        # 左端进线直连左极板
        ax.plot([curr_x, c_blk_cx - c_gap/2.0], [3.2, 3.2], color='#37474F', lw=2.0)
        self._draw_capacitor_symbol(ax, c_blk_cx, 3.2, "C_Block", c_blk_val, orientation='horizontal')
        # 右端出线直连右极板
        ax.plot([c_blk_cx + c_gap/2.0, p_out_x - 0.35], [3.2, 3.2], color='#37474F', lw=2.0)
        self._draw_port_symbol(ax, p_out_x, 3.2, "Port 2", "RF Output (天线端)\nZ_load = 50.0 Ω", '#388E3C', 'right')

        # 左下角 MSUB
        self._draw_msub_box(ax, -0.6, -2.7)
        ax.set_xlim(-1.2, 16.5)
        ax.set_ylim(-3.5, 11.5)

    # =========================================================================
    # 视角 B: 物理版图几何视角 (真实微带尺度与铜箔阶梯布局，无缝电气互连)
    # =========================================================================
    def _render_layout_view(self, ax: plt.Axes, components: List[CircuitComponentData]):
        ax.set_facecolor('#FFFFFF')
        ax.axis('off')

        tl_bias, c_block, c_bypass, main_series_tls, node_chain, node_stubs = self._analyze_topology(components)

        # 浅色边框与标题
        rect_border = patches.FancyBboxPatch((-2.0, -11.5), 30.0, 32.5, boxstyle="round,pad=0.2",
                                             ec='#CFD8DC', fc='#FFFFFF', lw=1.2)
        ax.add_patch(rect_border)
        ax.text(-0.5, 20.2, "View (b) 微带物理版图 —— CSTL 连续不规则流线轮廓 (已消除矩形阶梯突变)",
                fontsize=11.5, fontweight='bold', color='#263238', ha='left', va='top')

        # 介质基板背景
        sub_box = patches.Rectangle((-1.5, -10.8), 28.5, 30.2, fc='#FFFDE7', ec='#FFB300', lw=1.5, linestyle='--')
        ax.add_patch(sub_box)
        ax.text(-0.8, -10.1, "介质基板: Rogers 4350B (Er=3.66, H=0.762mm, T=35μm Cu)", fontsize=9, color='#B78103', fontweight='bold')

        # 1. Port 1 焊盘
        w_first = main_series_tls[0].params.get('W', 1.6) if main_series_tls else 1.6
        pad1 = patches.Rectangle((-0.5, -w_first/2.0), 0.8, w_first, fc='#1976D2', ec='#0D47A1', lw=1.2)
        ax.add_patch(pad1)
        ax.text(-0.7, 0, "Port 1\n(Drain)", ha='right', va='center', fontsize=9, fontweight='bold', color='#1976D2')

        # 2. 偏置线 TL_bias (向上延伸)
        if tl_bias:
            bias_w = tl_bias.params.get('W', 0.698)
            bias_l = tl_bias.params.get('L', 16.18)
            rect_bias = patches.Rectangle((-bias_w/2.0, w_first/2.0), bias_w, bias_l, fc='#D7CCC8', ec='#5D4037', lw=1.2)
            ax.add_patch(rect_bias)
            ax.text(bias_w/2.0 + 0.5, bias_l/2.0, f"TL_bias\nW={bias_w:.2f}\nL={bias_l:.2f}",
                    fontsize=8, color='#4E342E', fontweight='bold')
            # VDD 供电焊盘 (Port 3, 橙色铜皮)
            top_y = w_first / 2.0 + bias_l
            vdd_w = 1.8
            vdd_h = 1.4
            vdd_pad = patches.Rectangle((-0.9, top_y), vdd_w, vdd_h, fc='#FF9800', ec='#E65100', lw=1.2)
            ax.add_patch(vdd_pad)
            ax.text(0.0, top_y + 1.6, "Port 3 (+28V)\n(VDD焊盘)", ha='center', va='bottom', fontsize=7.5, fontweight='bold', color='#C2185B')

            # C_Bypass (0402 贴片电容, 黄褐色封装) - 标注放在下方
            cb_x = 1.6
            cb_y = top_y + 0.2
            rect_cb = patches.Rectangle((cb_x, cb_y), 1.6, 1.0, fc='#FFF59D', ec='#F57F17', lw=1.2)
            ax.add_patch(rect_cb)
            ax.text(cb_x + 0.8, cb_y - 0.3, "C_Bypass\n(15pF 0402)", ha='center', va='top', fontsize=7.5, fontweight='bold', color='#E65100')
            # 铜皮微带互联
            ax.plot([0.9, cb_x], [cb_y + 0.5, cb_y + 0.5], color='#E65100', lw=2.0)

            # GND 接地过孔 (右侧过孔打入底层地平面) - 标注放在上方
            via_x = cb_x + 2.5
            via_pad = patches.Circle((via_x, cb_y + 0.5), 0.55, fc='#CFD8DC', ec='#37474F', lw=1.2)
            ax.add_patch(via_pad)
            via_hole = patches.Circle((via_x, cb_y + 0.5), 0.22, fc='#263238', ec='#000000', lw=0.8)
            ax.add_patch(via_hole)
            ax.plot([cb_x + 1.6, via_x - 0.55], [cb_y + 0.5, cb_y + 0.5], color='#37474F', lw=2.0)
            ax.text(via_x, cb_y + 1.3, "GND Via\n(接地过孔)", ha='center', va='bottom', fontsize=7.2, color='#37474F', fontweight='bold')

        # 3. 主干多节级联 CSTL 连续流线型微带 (彻底消除矩形直角阶梯突变)
        num_main = len(main_series_tls)
        cstl_sections: List[CSTLSection] = []
        for idx, tl in enumerate(main_series_tls):
            w = tl.params.get('W', 1.6)
            l = tl.params.get('L', 5.0)
            if idx == 0:
                w_start = w
                w_end = (w + main_series_tls[1].params.get('W', 1.6)) / 2.0 if num_main > 1 else w
            elif idx == num_main - 1:
                w_start = (main_series_tls[idx-1].params.get('W', 1.6) + w) / 2.0
                w_end = 1.66  # 贴合输出端 50 欧微带
            else:
                w_start = (main_series_tls[idx-1].params.get('W', 1.6) + w) / 2.0
                w_end = (w + main_series_tls[idx+1].params.get('W', 1.6)) / 2.0

            c1 = [0.0, 0.12 * (-1)**idx, -0.06]
            c2 = [0.0, 0.08, 0.04 * (-1)**idx]
            sec = CSTLSection(
                length=l,
                w_start=w_start,
                w_end=w_end,
                m_order=2,
                c1=c1,
                c2=c2,
                num_points=50
            )
            cstl_sections.append(sec)

        curr_x = 0.3
        node_x = {'N_P1': 0.3}

        for idx, sec in enumerate(cstl_sections):
            tl = main_series_tls[idx]
            l = sec.length
            poly_pts = sec.generate_polygon_vertices(x_offset=curr_x, y_offset=0.0, angle_deg=0.0)
            color_fill = '#A5D6A7' if idx % 2 == 0 else '#FFE0B2'
            ec_color = '#1B5E20' if idx % 2 == 0 else '#E65100'
            poly_patch = patches.Polygon(poly_pts, closed=True, fc=color_fill, ec=ec_color, lw=1.6)
            ax.add_patch(poly_patch)

            # 沿中心绘制细点划线
            ax.plot([curr_x, curr_x + l], [0, 0], color=ec_color, linestyle=':', lw=1.0, alpha=0.6)

            # 标注 CSTL 流线尺寸
            w_mid = sec.get_width_at(l / 2.0)
            ax.text(curr_x + l/2.0, 0, f"{tl.comp_id} (CSTL)\nW_mid={w_mid:.2f}\nL={l:.2f}",
                    ha='center', va='center', fontsize=7.2, color='#263238', fontweight='bold')

            # 在接缝处标注 CSTL 连续过渡线
            if idx < num_main - 1:
                junc_x = curr_x + l
                ax.plot([junc_x, junc_x], [-sec.w_end/2.0, sec.w_end/2.0], color='#37474F', lw=1.0, linestyle='--')

            curr_x += l
            node_x[node_chain[idx + 1]] = curr_x

        # 4. 在各个主干节点处精确绘制支节 (MCROSS 谐波陷阱/支节)
        for node, st_list in node_stubs.items():
            if not st_list:
                continue
            jx = node_x[node]
            node_idx = node_chain.index(node)
            if node_idx > 0 and node_idx <= len(cstl_sections):
                w_junc = cstl_sections[node_idx - 1].w_end
            elif node_idx == 0:
                w_junc = cstl_sections[0].w_start
            else:
                w_junc = 1.6

            for st in st_list:
                st_w = st.params.get('W', 1.2)
                st_l = st.params.get('L', 5.0)
                is_top = 'top' in st.comp_id.lower()
                if is_top:
                    sx = jx - st_w / 2.0
                    sy = w_junc / 2.0
                    rect = patches.Rectangle((sx, sy), st_w, st_l, fc='#C8E6C9', ec='#2E7D32', lw=1.2)
                    ax.add_patch(rect)
                    ax.text(sx + st_w/2.0, sy + st_l + 0.4, f"{st.comp_id}\nW={st_w:.2f}, L={st_l:.2f}\n(Top 开路)",
                            ha='center', va='bottom', fontsize=7.5, color='#1B5E20', fontweight='bold')
                else:
                    # 向下挂载：末端节点紧贴主干末端左侧对齐，中间节点居中对齐
                    if node_idx == len(main_series_tls):
                        sx = jx - st_w
                    else:
                        sx = jx - st_w / 2.0
                    sy = -w_junc / 2.0 - st_l
                    rect = patches.Rectangle((sx, sy), st_w, st_l, fc='#C8E6C9', ec='#2E7D32', lw=1.2)
                    ax.add_patch(rect)
                    ax.text(sx + st_w/2.0, sy - 0.4, f"{st.comp_id}\nW={st_w:.2f}, L={st_l:.2f}\n(Bot 开路)",
                            ha='center', va='top', fontsize=7.5, color='#1B5E20', fontweight='bold')

        # 5. 隔直电容贴片 C_Block (紧紧贴在主干末端节点右侧，绝无空白空隙)
        c_blk_x = curr_x
        c_blk_rect = patches.Rectangle((c_blk_x, -0.6), 1.6, 1.2, fc='#FFF59D', ec='#F57F17', lw=1.2)
        ax.add_patch(c_blk_rect)
        ax.text(c_blk_x + 0.8, 1.0, "C_Block (15pF)", ha='center', va='bottom', fontsize=8, fontweight='bold', color='#E65100')

        # 6. 50Ω 输出微带与 Port 2 焊盘 (紧连 C_Block 右侧)
        p2_line_x = c_blk_x + 1.6
        p2_line_len = 2.5
        w_50 = 1.66
        rect_p2 = patches.Rectangle((p2_line_x, -w_50/2.0), p2_line_len, w_50, fc='#FFE0B2', ec='#E65100', lw=1.2)
        ax.add_patch(rect_p2)

        pad2 = patches.Rectangle((p2_line_x + p2_line_len, -w_50/2.0), 0.8, w_50, fc='#388E3C', ec='#1B5E20', lw=1.2)
        ax.add_patch(pad2)
        ax.text(p2_line_x + p2_line_len + 1.2, 0, "Port 2\n(RF Out 50Ω)", ha='left', va='center', fontsize=9, fontweight='bold', color='#388E3C')

        # 比例标尺: 5.0 mm
        scale_x0, scale_y0 = 15.0, -9.2
        ax.plot([scale_x0, scale_x0 + 5.0], [scale_y0, scale_y0], color='#212121', lw=3.0)
        ax.plot([scale_x0, scale_x0], [scale_y0 - 0.4, scale_y0 + 0.4], color='#212121', lw=2.0)
        ax.plot([scale_x0 + 5.0, scale_x0 + 5.0], [scale_y0 - 0.4, scale_y0 + 0.4], color='#212121', lw=2.0)
        ax.text(scale_x0 + 2.5, scale_y0 + 0.6, "比例标尺: 5.0 mm", ha='center', va='bottom', fontsize=9, fontweight='bold', color='#212121')

        ax.set_xlim(-2.5, 27.0)
        ax.set_ylim(-11.5, 21.0)

    # =========================================================================
    # 辅助绘图元件: 绘制专业微波符号
    # =========================================================================
    def _draw_mlin_symbol(self, ax, cx, cy, width, height, name, w_val, l_val, orientation='horizontal'):
        """绘制微带线 MLIN 原理图符号与蓝色参数文本 (ADS 经典样式)"""
        box = patches.Rectangle((cx - width/2.0, cy - height/2.0), width, height,
                                fc='#FFF9C4', ec='#F57F17', lw=1.4, zorder=3)
        ax.add_patch(box)
        if orientation == 'horizontal':
            ax.plot([cx - width/2.0 + 0.2, cx + width/2.0 - 0.2], [cy, cy], color='#F57F17', lw=1.0, linestyle=':')
            ax.text(cx, cy + height/2.0 + 0.25, f"MLIN: {name}", ha='center', va='bottom', fontsize=9, fontweight='bold', color='#263238')
            ax.text(cx, cy - height/2.0 - 0.25, f"W={w_val:.3f} mm\nL={l_val:.3f} mm",
                    ha='center', va='top', fontsize=8.5, color='#0277BD', fontweight='bold')
        else:
            ax.plot([cx, cx], [cy - height/2.0 + 0.2, cy + height/2.0 - 0.2], color='#F57F17', lw=1.0, linestyle=':')
            ax.text(cx + width/2.0 + 0.25, cy, f"MLIN: {name}\nW={w_val:.3f} mm\nL={l_val:.3f} mm",
                    ha='left', va='center', fontsize=8.5, color='#0277BD', fontweight='bold')

    def _draw_capacitor_symbol(self, ax, cx, cy, name, c_val, orientation='horizontal'):
        """绘制电容符号 (两平行板)"""
        plate_len = 0.7
        gap = 0.25
        if orientation == 'horizontal':
            ax.plot([cx - gap/2.0, cx - gap/2.0], [cy - plate_len/2.0, cy + plate_len/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.plot([cx + gap/2.0, cx + gap/2.0], [cy - plate_len/2.0, cy + plate_len/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.text(cx, cy + plate_len/2.0 + 0.25, f"C: {name}", ha='center', va='bottom', fontsize=8.5, fontweight='bold', color='#263238')
            ax.text(cx, cy - plate_len/2.0 - 0.25, f"C={c_val:.1f} pF", ha='center', va='top', fontsize=8.5, color='#0277BD', fontweight='bold')
        else:
            ax.plot([cx - plate_len/2.0, cx + plate_len/2.0], [cy + gap/2.0, cy + gap/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.plot([cx - plate_len/2.0, cx + plate_len/2.0], [cy - gap/2.0, cy - gap/2.0], color='#E65100', lw=2.5, zorder=4)
            ax.text(cx + plate_len/2.0 + 0.3, cy, f"C: {name}\nC={c_val:.1f} pF", ha='left', va='center', fontsize=8.5, color='#0277BD', fontweight='bold')

    def _draw_port_symbol(self, ax, px, py, port_label, desc, color, align='left'):
        """绘制射频高频端口符号"""
        circ = patches.Circle((px, py), 0.32, fc=color, ec='#000000', lw=1.2, zorder=6)
        ax.add_patch(circ)
        ax.text(px, py, port_label.replace("Port ", "P"), ha='center', va='center', fontsize=8.5, fontweight='bold', color='#FFFFFF', zorder=7)

        offset_x = 0.5 if align in ['left', 'right'] else 0.0
        offset_y = 0.5 if align == 'top' else -0.5 if align == 'bottom' else 0.0
        ha_val = 'right' if align == 'left' else 'left' if align == 'right' else 'center'

        ax.text(px + (0.5 if align == 'right' else -0.5 if align == 'left' else 0),
                py + (0.6 if align == 'top' else -0.6 if align == 'bottom' else 0),
                f"[{port_label}]\n{desc}", ha=ha_val, va='center', fontsize=8.5, fontweight='bold', color=color)

    def _draw_ground_symbol(self, ax, gx, gy):
        """绘制标准电气接地符号"""
        ax.plot([gx - 0.4, gx + 0.4], [gy, gy], color='#263238', lw=2.0)
        ax.plot([gx - 0.25, gx + 0.25], [gy - 0.15, gy - 0.15], color='#263238', lw=1.6)
        ax.plot([gx - 0.1, gx + 0.1], [gy - 0.3, gy - 0.3], color='#263238', lw=1.2)

    def _draw_msub_box(self, ax, x0, y0):
        """绘制 ADS MSUB 基板定义卡"""
        msub_box = patches.FancyBboxPatch((x0, y0), 5.5, 1.6, boxstyle="round,pad=0.1",
                                          fc='#ECEFF1', ec='#90A4AE', lw=1.0)
        ax.add_patch(msub_box)
        ax.text(x0 + 0.3, y0 + 1.2, "MSUB: Rogers 4350B", fontsize=9, fontweight='bold', color='#37474F')
        ax.text(x0 + 0.3, y0 + 0.4, "H=0.762mm, Er=3.66, Mur=1.0\nCond=5.813e7, T=0.035mm, TanD=0.0037",
                fontsize=7.8, color='#546E7A')
