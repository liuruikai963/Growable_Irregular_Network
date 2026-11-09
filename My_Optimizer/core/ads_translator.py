# -*- coding: utf-8 -*-
"""
ADS Netlist Translator (电路图到 ADS 原理图网表生成器)
严格复刻 IEEE T-MTT 2026 顶级论文:
'Automated Broadband Power Amplifier Design via Circuit-Graph Evolution and Layout-Aware Synthesis'
Section II-B: Circuit Graph Simulation Framework
将 CircuitGraph 自动编译为兼容 Keysight ADS (hpeesofsim) 的标准微带电路网表
"""

import sys
import config
from typing import Optional
from circuit_graph import CircuitGraph

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


class ADSNetlistTranslator:
    """
    负责将 CircuitGraph 二部图转换为 Keysight ADS 标准语法网表文本 (.net)
    """
    def __init__(
        self,
        er: float = config.SUB_ER,
        h_mm: float = config.SUB_H_MM,
        t_mm: float = config.COPPER_T_MM,
        tand: float = config.SUB_TAND,
        cond: float = config.COPPER_COND,
        f_start_ghz: float = 1.8,
        f_stop_ghz: float = 4.0,
        f_step_ghz: float = 0.05,
        z_port1: complex = 50.0,
        z_port2: complex = 50.0
    ):
        self.er = er
        self.h_mm = h_mm
        self.t_mm = t_mm
        self.tand = tand
        self.cond = cond
        self.f_start_ghz = f_start_ghz
        self.f_stop_ghz = f_stop_ghz
        self.f_step_ghz = f_step_ghz
        self.z_port1 = complex(z_port1)
        self.z_port2 = complex(z_port2)

    def generate_elements(self, graph: CircuitGraph) -> str:
        """
        生成纯电路元件网表行 (MLIN 微带线、C 集中电容)，节点自动映射
        """
        # 端口节点映射
        p_drain_net = None
        p_rf_out_net = None
        p_vdd_net = None

        for c_id in ('P_Drain', 'P1', 'Port_Drain', 'P_Source', 'P_Src', 'Port_Source'):
            if c_id in graph.comp_to_nets and graph.comp_to_nets[c_id]:
                p_drain_net = graph.comp_to_nets[c_id][0]
                break

        for c_id in ('P_RF_Out', 'P2', 'Port_RF_Out', 'P_Gate', 'Port_Gate'):
            if c_id in graph.comp_to_nets and graph.comp_to_nets[c_id]:
                p_rf_out_net = graph.comp_to_nets[c_id][0]
                break

        for c_id in ('P_VDD', 'P3', 'Port_VDD', 'P_VGS', 'Port_VGS', 'P_Vgs'):
            if c_id in graph.comp_to_nets and graph.comp_to_nets[c_id]:
                p_vdd_net = graph.comp_to_nets[c_id][0]
                break

        def map_net(net_id: str) -> str:
            # 地网络映射到 ADS 全局参考地 0
            if net_id in graph.nets and graph.nets[net_id].is_ground:
                return "0"
            if net_id == p_drain_net:
                return "N_P1"
            elif net_id == p_rf_out_net:
                return "N_P2"
            elif net_id == p_vdd_net:
                return "N_P3"
            return f"net_{net_id}"

        from network_contract import junctions, validate_graph_junctions
        validate_graph_junctions(graph)
        endpoints, tees = {}, []
        junction_list = junctions(graph)
        for i, j in enumerate(junction_list):
            is_cross = (j.get('type') == 'CROSS' or len(j.get('branches', [])) == 2)
            if is_cross:
                ns = [f'J{i}_P{k}' for k in (1, 2, 3, 4)]
                if len(j['main']) == 1:
                    ns[0] = map_net(j['net'])
                    main_pins = (2,)
                else:
                    main_pins = (1, 2)
                for cid, pin in zip(j['main'], main_pins):
                    endpoints[cid, j['net']] = ns[pin - 1]
                branches = j.get('branches', [j['branch']])
                endpoints[branches[0], j['net']] = ns[2]
                endpoints[branches[1], j['net']] = ns[3]
                widths = ' '.join(f'W{k}={w:.6f} mm' for k, w in enumerate(j['widths'], 1))
                tees.append(f'MSCROSS:Cross_{i} {" ".join(ns)} {widths} Subst="MSub1"')
            else:
                ns = [f'J{i}_P{k}' for k in (1, 2, 3)]
                if j.get('lumped_groups'):
                    main_pins = ()
                    if j.get('external_port'): ns[0] = map_net(j['net'])
                    for pin,group in enumerate(j['lumped_groups'],2 if j.get('external_port') else 1):
                        for cid in group: endpoints[cid,j['net']] = ns[pin-1]
                elif len(j['main']) == 1:
                    ns[0] = map_net(j['net'])
                    main_pins = (2,)
                else:
                    main_pins = (1, 2)
                for cid, pin in zip(j['main'], main_pins):
                    endpoints[cid, j['net']] = ns[pin - 1]
                endpoints[j['branch'], j['net']] = ns[2]
                widths = ' '.join(f'W{k}={w:.6f} mm' for k, w in enumerate(j['widths'], 1))
                tees.append(f'MTEE_ADS:Tee_{i} {" ".join(ns)} {widths} Subst="MSub1"')

        # MSTEP 彻底废除，相邻不同宽度的 MLIN 共享同一网络节点直接相连
        lines = []
        for comp_id, comp in graph.components.items():
            nets = graph.comp_to_nets.get(comp_id, [])
            if comp.comp_type == 'TL' and len(nets) == 2:
                n1_str = endpoints.get((comp_id, nets[0]), map_net(nets[0]))
                n2_str = endpoints.get((comp_id, nets[1]), map_net(nets[1]))
                w = comp.params.get('W', 1.66)
                l = comp.params.get('L', 5.0)  # 彻底废除 MTEE 扣减，标称长度回归本质
                from microstrip import validate_dimensions
                validate_dimensions(float(w), float(l), comp_id=comp_id)
                annotations=[]
                if 'layout_side' in comp.params: annotations.append(f"layout_side={int(comp.params['layout_side'])}")
                if comp.params.get('interface_role'):
                    annotations.append(f"interface_role={comp.params['interface_role']}")
                note = ' ; '+' '.join(annotations) if annotations else ''
                lines.append(f'MLIN:{comp_id} {n1_str} {n2_str} W={w:.6f} mm L={l:.6f} mm Subst="MSub1"{note}')
            elif comp.comp_type == 'C' and len(nets) == 2:
                n1_str = endpoints.get((comp_id,nets[0]),map_net(nets[0]))
                n2_str = endpoints.get((comp_id,nets[1]),map_net(nets[1]))
                c_val = comp.params.get('C', 15.0)
                pn = comp.params.get('part_number', 'GRM1555C1H150GA01')
                lines.append(f'C:{comp_id} {n1_str} {n2_str} C={c_val:.3f} pF ; PartNumber="{pn}"')
            elif comp.comp_type == 'R' and len(nets) == 2:
                n1_str = endpoints.get((comp_id,nets[0]),map_net(nets[0]))
                n2_str = endpoints.get((comp_id,nets[1]),map_net(nets[1]))
                r_val = comp.params.get('R', 3.0)
                lines.append(f'R:{comp_id} {n1_str} {n2_str} R={r_val:.3f} ; Package="0402"')

        return "\n".join(lines + tees)

    def generate_sparam_netlist(self, graph: CircuitGraph, out_dataset: str = "sp_test") -> str:
        """
        生成用于快速 S 参数计算的完整 ADS 网表 (支持二端口或三端口)
        """
        if abs(self.z_port1.imag) > 1e-6:
            p1_str = f'Port:P1 N_P1 0 Num=1 Z=complex({self.z_port1.real:.4f}, {self.z_port1.imag:.4f})'
        else:
            p1_str = f'Port:P1 N_P1 0 Num=1 Z={self.z_port1.real:.4f}'

        if abs(self.z_port2.imag) > 1e-6:
            p2_str = f'Port:P2 N_P2 0 Num=2 Z=complex({self.z_port2.real:.4f}, {self.z_port2.imag:.4f})'
        else:
            p2_str = f'Port:P2 N_P2 0 Num=2 Z={self.z_port2.real:.4f}'

        # 判断是否是三端口 (包含 P_VDD 或 P_VGS)
        has_p3 = any(c_id in ('P_VDD', 'P3', 'Port_VDD', 'P_VGS', 'Port_VGS', 'P_Vgs') for c_id in graph.components)

        lines = [
            f"; ===========================================================",
            f"; ADS Netlist generated from CircuitGraph: {graph.name}",
            f"; Automated Broadband PA Design via Circuit-Graph Evolution",
            f"; ===========================================================",
            "",
            "; --- 1. 微带基板定义 (MSUB) ---",
            f'model MSub1 MSUB H={self.h_mm} mm Er={self.er} Mur=1 Cond={self.cond} T={self.t_mm} mm TanD={self.tand} Rough=0.0 mm',
            "",
            "; --- 2. 端口定义 (Port) ---",
            p1_str,
            p2_str,
        ]

        if has_p3:
            # 3端口仿真时，VDD 端口为 Port 3 (50 Ohm 负载或旁路检测)
            lines.append('Short:Bias_RF N_P3 0 Mode=0' if getattr(self,'bias_rf_short',False)
                         else 'Port:P3 N_P3 0 Num=3 Z=50.0')

        lines.extend([
            "",
            "; --- 3. 微带与电容元件 (MLIN, C) ---",
            self.generate_elements(graph),
            "",
            "; --- 4. 仿真控制器 (S_Param) ---",
            f'SweepPlan:Plan1 Start={self.f_start_ghz} GHz Stop={self.f_stop_ghz} GHz Step={self.f_step_ghz} GHz',
            f'S_Param:SP1 SweepPlan="Plan1"',
            ""
        ])

        return "\n".join(lines)


if __name__ == '__main__':
    from circuit_graph import create_3port_skeleton

    print("=== 测试: 将 3 端口骨架电路图导出为 ADS 网表文本 ===")
    g = create_3port_skeleton()
    translator = ADSNetlistTranslator()
    netlist_text = translator.generate_sparam_netlist(g)
    print(netlist_text)
