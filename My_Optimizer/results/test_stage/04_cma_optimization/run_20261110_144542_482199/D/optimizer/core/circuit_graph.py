# -*- coding: utf-8 -*-
"""
Circuit-Graph Representation (无向二部图电路表示)
严格复刻 IEEE T-MTT 2026 顶级论文:
'Automated Broadband Power Amplifier Design via Circuit-Graph Evolution and Layout-Aware Synthesis'
Section II-A: Circuit Graph Representation
"""

import copy
import math
import os
import sys
from typing import Dict, List, Optional, Set, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
for _p in (CURRENT_DIR, PARENT_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


class ComponentNode:
    """
    元件节点 (Component Node)
    对应微带传输线 (TL)、电路端口 (Port) 或集中参数电容 (C)
    """
    def __init__(
        self,
        node_id: str,
        comp_type: str,  # 'TL' (Microstrip Line), 'Port' 或 'C' (Capacitor)
        params: Optional[Dict[str, float]] = None,
        is_locked: bool = False,  # 是否锁定不可删除 (例如固定端口、隔直电容)
        birth_generation: int = 0  # 出生世代 (用于幼苗免死保护期机制)
    ):
        self.node_id = node_id
        self.comp_type = comp_type
        # 针对微带线: W (mm), L (mm)
        # 针对电容: C (pF)
        # 针对端口: Z0 (Ohm)
        self.params = params if params else {}
        self.is_locked = is_locked
        self.birth_generation = birth_generation

    def __repr__(self):
        if self.comp_type == 'TL':
            w = self.params.get('W', 1.0)
            l = self.params.get('L', 5.0)
            return f"TL[{self.node_id}](W={w:.2f}mm, L={l:.2f}mm, Gen={self.birth_generation})"
        elif self.comp_type == 'C':
            c = self.params.get('C', 15.0)
            return f"C[{self.node_id}]({c:.1f}pF)"
        elif self.comp_type == 'Port':
            z0 = self.params.get('Z0', 50.0)
            return f"Port[{self.node_id}](Z0={z0:.0f}Ω)"
        return f"Comp[{self.node_id}:{self.comp_type}]"


class NetNode:
    """
    网络连接节点 (Net Node)
    代表元件之间的物理连接点 (Junction)
    根据连接的元件数量 (度数 degree)，物理上映射为:
      degree = 1: 开路悬空 (Open Stub) 或接地 (Ground Via)
      degree = 2: 阶梯变宽接头 (Step)
      degree = 3: T 型三叉接头 (Tee)
      degree = 4: 十字交叉接头 (Cross)
    论文硬约束: 除地网络外，Net 节点度数最大为 4 (物理版图支持的最大接头)
    """
    def __init__(self, net_id: str, is_ground: bool = False):
        self.net_id = net_id
        self.is_ground = is_ground

    def get_junction_type(self, degree: int) -> str:
        if self.is_ground:
            return 'GND_VIA'
        if degree == 1:
            return 'OPEN_STUB'
        elif degree == 2:
            return 'STEP'
        elif degree == 3:
            return 'TEE'
        elif degree == 4:
            return 'CROSS'
        else:
            return f'HIGH_DEGREE_{degree}'

    def __repr__(self):
        gnd_str = " (GND)" if self.is_ground else ""
        return f"Net[{self.net_id}{gnd_str}]"


class CircuitGraph:
    """
    无向二部图电路模型 (Bipartite Circuit Graph)
    核心铁律:
      1. 边只连接 ComponentNode 和 NetNode (二部性)
      2. Component 绝不直接连 Component，Net 绝不直接连 Net
      3. 每个二端元件 (如 TL) 必须且只能连接 2 个 Net 节点 (两端端子)
      4. 每个单端元件 (如 Port) 必须且只能连接 1 个 Net 节点
    """
    def __init__(self, name: str = "MatchingNetwork"):
        self.name = name
        self.components: Dict[str, ComponentNode] = {}
        self.nets: Dict[str, NetNode] = {}
        
        # 邻接关系:
        # comp_to_nets: comp_id -> list of net_id
        # net_to_comps: net_id -> list of comp_id
        self.comp_to_nets: Dict[str, List[str]] = {}
        self.net_to_comps: Dict[str, List[str]] = {}

        self._comp_counter = 0
        self._net_counter = 0

    def add_component(self, comp: ComponentNode) -> None:
        self.components[comp.node_id] = comp
        if comp.node_id not in self.comp_to_nets:
            self.comp_to_nets[comp.node_id] = []

    def add_net(self, net: NetNode) -> None:
        self.nets[net.net_id] = net
        if net.net_id not in self.net_to_comps:
            self.net_to_comps[net.net_id] = []

    def connect(self, comp_id: str, net_id: str) -> None:
        """连接一个元件节点和一个网络连接节点"""
        assert comp_id in self.components, f"元件 {comp_id} 不存在"
        assert net_id in self.nets, f"网络节点 {net_id} 不存在"

        if net_id not in self.comp_to_nets[comp_id]:
            self.comp_to_nets[comp_id].append(net_id)
        if comp_id not in self.net_to_comps[net_id]:
            self.net_to_comps[net_id].append(comp_id)

    def disconnect(self, comp_id: str, net_id: str) -> None:
        """断开一个元件与网络节点的连接"""
        if comp_id in self.comp_to_nets and net_id in self.comp_to_nets[comp_id]:
            self.comp_to_nets[comp_id].remove(net_id)
        if net_id in self.net_to_comps and comp_id in self.net_to_comps[net_id]:
            self.net_to_comps[net_id].remove(comp_id)

    def remove_component(self, comp_id: str) -> None:
        """删除元件并断开所有连接"""
        if comp_id not in self.components:
            return
        if self.components[comp_id].is_locked:
            raise ValueError(f"元件 {comp_id} 是锁定端口/骨架，不可删除！")

        connected_nets = list(self.comp_to_nets.get(comp_id, []))
        for net_id in connected_nets:
            self.disconnect(comp_id, net_id)

        del self.components[comp_id]
        del self.comp_to_nets[comp_id]

    def remove_net(self, net_id: str) -> None:
        """删除网络节点"""
        if net_id not in self.nets:
            return
        connected_comps = list(self.net_to_comps.get(net_id, []))
        for comp_id in connected_comps:
            self.disconnect(comp_id, net_id)

        del self.nets[net_id]
        del self.net_to_comps[net_id]

    def new_comp_id(self, prefix: str = "TL") -> str:
        self._comp_counter += 1
        return f"{prefix}_{self._comp_counter}"

    def new_net_id(self, prefix: str = "N") -> str:
        self._net_counter += 1
        return f"{prefix}_{self._net_counter}"

    def get_component_count(self) -> int:
        """微带传输线数量 (用于复杂度惩罚计算)"""
        return sum(1 for c in self.components.values() if c.comp_type == 'TL')

    def get_topology_signature(self, include_params: bool = True) -> str:
        """生成电路拓扑结构与几何尺寸的唯一字符串签名 (用于个体查重与哈希去重)"""
        parts = []
        for c_id in sorted(self.components.keys()):
            c = self.components[c_id]
            nets = ",".join(sorted(self.comp_to_nets.get(c_id, [])))
            if include_params:
                p_str = ",".join(f"{k}:{round(v, 2)}" for k, v in sorted(c.params.items()) if isinstance(v, (int, float)))
                parts.append(f"{c_id}({c.comp_type}|{nets}|{p_str})")
            else:
                parts.append(f"{c_id}({c.comp_type}|{nets})")
        return ";".join(parts)

    def is_valid_bipartite(self) -> Tuple[bool, str]:
        """严格校验是否满足二部图物理规则"""
        ports = [c for c in self.components.values() if c.comp_type == 'Port']
        if len(ports) < 2:
            return False, "电路缺少至少 2 个端口"

        for c_id, comp in self.components.items():
            nets = self.comp_to_nets.get(c_id, [])
            if comp.comp_type == 'TL' and len(nets) != 2:
                return False, f"微带线 {c_id} 未正确连接两个端子 (当前连接数: {len(nets)})"
            elif comp.comp_type == 'C' and len(nets) != 2:
                return False, f"电容 {c_id} 未正确连接两个端子 (当前连接数: {len(nets)})"
            elif comp.comp_type == 'Port' and len(nets) != 1:
                return False, f"端口 {c_id} 未正确连接单个端子 (当前连接数: {len(nets)})"

        for n_id, net in self.nets.items():
            deg = len(self.net_to_comps.get(n_id, []))
            if not net.is_ground and deg > 4:
                return False, f"网络接头 {n_id} 连接了 {deg} 个元件，超过了物理 Cross 接头最大允许值 (4)"

        return True, "合法二部图电路"

    def check_topological_invariants(self) -> Tuple[bool, str, Dict[str, float]]:
        """
        创新点二核心：Drain–RF–VDD 三端口图拓扑不变量硬约束校验引擎
        
        三大不变量 (Topological Invariants):
          1. I_DC-Pass: VDD 到 Drain 必须存在纯直流金属连通路径 (仅经 TL 微带线, 不穿透电容),
             且总直流电阻 R_dc <= 0.3 Ohm (保证 1.5A 大电流压降 < 0.45V).
          2. I_DC-Block: Drain 与 VDD 直流高压绝对不可通过金属微带直通 RF_Out 端口 (必须被隔直电容物理阻断).
          3. I_RF-Bypass: VDD 供电节点必须有旁路电容 C_Bypass 直连地 (is_ground=True), 阻止射频倒灌.
          
        返回: (is_valid, reason, metrics)
        """
        # 识别端口
        p_drain_id = None
        p_rf_out_id = None
        p_vdd_id = None

        for c_id, comp in self.components.items():
            if comp.comp_type == 'Port':
                if c_id in ('P_Drain', 'P1', 'Port_Drain'):
                    p_drain_id = c_id
                elif c_id in ('P_RF_Out', 'P2', 'Port_RF_Out'):
                    p_rf_out_id = c_id
                elif c_id in ('P_VDD', 'P3', 'Port_VDD'):
                    p_vdd_id = c_id

        # 若非三端口结构，退化为传统二端口网络，不做三端口不变量约束
        if not p_vdd_id:
            return True, "二端口网络 (无 VDD 端口，不校验三端口不变量)", {}

        if not p_drain_id or not p_rf_out_id:
            return False, "缺少 Drain 或 RF_Out 核心端口", {}

        net_drain = self.comp_to_nets[p_drain_id][0]
        net_rf_out = self.comp_to_nets[p_rf_out_id][0]
        net_vdd = self.comp_to_nets[p_vdd_id][0]

        # -------------------------------------------------------------
        # 1. BFS 遍历纯直流金属导电通路 (仅 TL 微带线，电容在直流下视为断开)
        # -------------------------------------------------------------
        # 铜箔方块电阻 rho_s = 1 / (sigma * T) = 1 / (5.813e7 * 0.035e-3) ~= 0.0004914 Ohm/sq
        rho_s = 0.0004914

        from collections import deque
        queue = deque([(net_vdd, 0.0)])
        visited_nets: Dict[str, float] = {net_vdd: 0.0}

        drain_reachable = False
        min_rdc_to_drain = float('inf')

        while queue:
            curr_net, curr_r = queue.popleft()
            if curr_net == net_drain:
                drain_reachable = True
                if curr_r < min_rdc_to_drain:
                    min_rdc_to_drain = curr_r

            for comp_id in self.net_to_comps.get(curr_net, []):
                comp = self.components[comp_id]
                # 只有微带线 TL 能传导直流电
                if comp.comp_type == 'TL':
                    w_mm = comp.params.get('W', 1.0)
                    l_mm = comp.params.get('L', 5.0)
                    r_elem = rho_s * (l_mm / max(w_mm, 0.01))

                    nets = self.comp_to_nets[comp_id]
                    other_net = nets[1] if nets[0] == curr_net else nets[0]
                    new_r = curr_r + r_elem

                    if other_net not in visited_nets or new_r < visited_nets[other_net]:
                        visited_nets[other_net] = new_r
                        queue.append((other_net, new_r))

        # 校验不变量 1: I_DC-Pass (VDD 到 Drain 连通且低阻)
        if not drain_reachable:
            return False, "I_DC-Pass 违背: VDD 到 Drain 无纯金属连通路径，芯片断电无法工作！", {"R_dc": float('inf')}

        if min_rdc_to_drain > 0.30:
            return False, f"I_DC-Pass 违背: 直流电阻过大 (R_dc={min_rdc_to_drain:.4f}Ω > 0.3Ω)，大电流存在烧线风险！", {"R_dc": min_rdc_to_drain}

        # 校验不变量 2: I_DC-Block (28V 绝不可到达 RF_Out)
        if net_rf_out in visited_nets:
            return False, "I_DC-Block 违背: 28V 直流高压直通 RF 输出端，无电容隔直阻断，将烧毁 50Ω 负载/仪器！", {"R_dc": min_rdc_to_drain}

        # 校验不变量 3: I_RF-Bypass (VDD 供电端必须有旁路电容接地)
        has_rf_bypass = False
        for cid, comp in self.components.items():
            if comp.comp_type != 'C' or not any(self.nets[n].is_ground for n in self.comp_to_nets[cid]):
                continue
            signal = next(n for n in self.comp_to_nets[cid] if not self.nets[n].is_ground)
            if signal in visited_nets:
                has_rf_bypass = True
                break

        if not has_rf_bypass:
            return False, "I_RF-Bypass 违背: VDD 供电节点缺少对地射频旁路电容 (C_bypass)，射频信号将倒灌进电源！", {"R_dc": min_rdc_to_drain}

        metrics = {
            "R_dc_Ohm": min_rdc_to_drain,
            "has_dc_pass": True,
            "has_dc_block": True,
            "has_rf_bypass": True
        }
        return True, "三重图拓扑不变量完全守恒 (DC通/RF隔/电源旁路全达标)", metrics

    def get_dc_path_components(self) -> set:
        """
        获取从 VDD 端口到 Drain 端口的直流微带通路上的所有元件 ID (用于绝对免死剪枝保护)
        """
        p_drain_id = None
        p_vdd_id = None
        for c_id, comp in self.components.items():
            if comp.comp_type == 'Port':
                if c_id in ('P_Drain', 'P1', 'Port_Drain'):
                    p_drain_id = c_id
                elif c_id in ('P_VDD', 'P3', 'Port_VDD'):
                    p_vdd_id = c_id
        if not p_drain_id or not p_vdd_id:
            return set()

        net_drain = self.comp_to_nets[p_drain_id][0]
        net_vdd = self.comp_to_nets[p_vdd_id][0]

        from collections import deque
        queue = deque([(net_vdd, set())])
        visited_nets = {net_vdd}

        while queue:
            curr_net, comps = queue.popleft()
            if curr_net == net_drain:
                return comps

            for comp_id in self.net_to_comps.get(curr_net, []):
                comp = self.components[comp_id]
                if comp.comp_type == 'TL':
                    nets = self.comp_to_nets[comp_id]
                    other_net = nets[1] if nets[0] == curr_net else nets[0]
                    if other_net not in visited_nets:
                        visited_nets.add(other_net)
                        new_comps = set(comps)
                        new_comps.add(comp_id)
                        queue.append((other_net, new_comps))

        return set()

    def get_rf_main_path_components(self) -> set:
        """
        获取从射频输入/漏极端口(P1/Drain)到射频输出端口(P2/RF_Out)的主射频微带通路上的元件 ID 集合
        """
        p1_id, p2_id = None, None
        for c_id, comp in self.components.items():
            if comp.comp_type == 'Port':
                if c_id in ('P_Drain', 'P1', 'Port_Drain', 'Port_In'):
                    p1_id = c_id
                elif c_id in ('P_RF_Out', 'P2', 'Port_RF_Out', 'Port_Out'):
                    p2_id = c_id
        if not p1_id or not p2_id:
            return set()

        net_start = self.comp_to_nets[p1_id][0]
        net_end = self.comp_to_nets[p2_id][0]

        from collections import deque
        queue = deque([(net_start, set())])
        visited_nets = {net_start}

        while queue:
            curr_net, comps = queue.popleft()
            if curr_net == net_end:
                return comps

            for comp_id in self.net_to_comps.get(curr_net, []):
                comp = self.components[comp_id]
                # 射频通路允许穿透 TL 微带线和 C 隔直电容 (直流通路才阻断电容)
                if comp.comp_type in ('TL', 'C') and 'trap' not in comp_id.lower() and 'dstub' not in comp_id.lower():
                    nets = self.comp_to_nets[comp_id]
                    if len(nets) == 2:
                        other_net = nets[1] if nets[0] == curr_net else nets[0]
                        if other_net not in visited_nets:
                            visited_nets.add(other_net)
                            new_comps = set(comps)
                            new_comps.add(comp_id)
                            queue.append((other_net, new_comps))

        return set()

    def get_rf_main_path_nets(self) -> set:
        """
        获取射频主干通路上的所有节点 ID 集合 (用于物理导向变异优先在主通路调谐)
        """
        main_comps = self.get_rf_main_path_components()
        main_nets = set()
        for c_id in main_comps:
            for n_id in self.comp_to_nets.get(c_id, []):
                if not self.nets[n_id].is_ground:
                    main_nets.add(n_id)
        return main_nets

    def clone(self) -> 'CircuitGraph':
        """深拷贝当前电路图"""
        return copy.deepcopy(self)

    def summary(self) -> str:
        """打印电路图的拓扑摘要"""
        valid, msg = self.is_valid_bipartite()
        valid_tag = "[合法]" if valid else f"[非法: {msg}]"
        lines = [
            f"=== 电路二部图: {self.name} ===",
            f"合法性: {valid_tag}",
            f"微带线总数 (复杂度 n): {self.get_component_count()}",
            "--- 元件列表 ---"
        ]
        for c_id, comp in self.components.items():
            connected = self.comp_to_nets.get(c_id, [])
            lines.append(f"  - {comp}  <--->  连接网络: {connected}")

        lines.append("--- 网络连接点 (Junctions) ---")
        for n_id, net in self.nets.items():
            comps = self.net_to_comps.get(n_id, [])
            j_type = net.get_junction_type(len(comps))
            lines.append(f"  - {net} [类型: {j_type}, 度数: {len(comps)}]  <--->  连接元件: {comps}")

        return "\n".join(lines)


def initial_output_bias_params(freq_ghz: Optional[float] = None) -> Dict[str, float]:
    """Return the existing quarter-guided-wavelength output bias seed dimensions."""
    try:
        import config
        from microstrip import lambda_g_mm
        import math
        band = getattr(config, "TARGET_BAND", (3.2, 4.3))
        f_center = float(freq_ghz) if freq_ghz is not None else math.sqrt(float(band[0]) * float(band[1]))
        w_b = float(getattr(config, "TL_BIAS_HIGH_Z_MIN_WIDTH_MM", 0.80))
        return {"W": w_b, "L": round(lambda_g_mm(f_center, w_b) * 0.250, 2)}
    except Exception:
        return {"W": 0.80, "L": 16.80}


def initial_trunk_width_mm(is_input: bool = False) -> float:
    """
    版本37: 初始骨架微带线宽解析推导 (消灭写死常数与 50Ω 开局闲置)
    - 输出侧 (Drain): Z0_seed = sqrt(50.0 * R_load_mean) ≈ sqrt(50 * 15.0) ≈ 27.4 Ω -> W ≈ 3.96 mm
    - 输入侧 (Gate): Z0_seed = sqrt(50.0 * 8.0) = 20.0 Ω (兼顾 17:1 降阻与工艺线宽上限) -> W ≈ 5.88 mm
    """
    try:
        from microstrip import w_from_z0
        if is_input:
            # 输入侧: 目标实部极低 (2.5~6.5Ω)，取几何均值中间过渡阻抗 20Ω，开局即分担强力降阻任务
            z0 = 20.0
            return round(float(w_from_z0(z0)), 2)
        else:
            # 输出侧: 由 Load-Pull 标称最优负载阻抗实部均值 (~15.0Ω) 导出
            z0 = math.sqrt(50.0 * 15.0)
            return round(float(w_from_z0(z0)), 2)
    except Exception:
        return 5.88 if is_input else 3.96


def initial_trunk_length_mm(w_mm: float) -> float:
    """
    版本37: 初始骨架微带线长解析推导 (Commensurate Line Richards 变换 λg/8 黄金基元)
    f0 = sqrt(f_min * f_max)
    L_init = round(lambda_g(f0, w_mm) / 8.0, 2) ≈ 6.5~6.6 mm (45° 电长度)
    """
    try:
        import config
        from microstrip import lambda_g_mm
        band = getattr(config, "TARGET_BAND", (2.6, 4.0))
        f_center = math.sqrt(float(band[0]) * float(band[1]))
        return round(float(lambda_g_mm(f_center, w_mm)) * 0.125, 2)
    except Exception:
        return 6.52


def add_fixed_interfaces(graph: CircuitGraph, role: str) -> CircuitGraph:
    """将射频及偏置端的固定接口微带并入现有网络；不得重复插入。"""
    import config
    from network_contract import port_net
    if role not in ('in', 'out'):
        raise ValueError('固定接口角色必须是 in 或 out')
    for kind in ('rf', 'bias'):
        tag = f'{role}_{kind}_interface'
        if any(c.params.get('interface_role') == tag for c in graph.components.values()):
            raise ValueError(f'固定接口重复: {tag}')
        port_role = ('source' if role == 'in' else 'rf') if kind == 'rf' else 'bias'
        node = port_net(graph, port_role)
        port = next(cid for cid in graph.net_to_comps[node] if graph.components[cid].comp_type == 'Port')
        new_node = graph.new_net_id('N_interface')
        graph.add_net(NetNode(new_node))
        graph.disconnect(port, node)
        graph.connect(port, new_node)
        if kind == 'bias':
            bypass = [cid for cid in graph.net_to_comps[node] if graph.components[cid].comp_type == 'C'
                      and any(graph.nets[n].is_ground for n in graph.comp_to_nets[cid])]
            if len(bypass) != 1:
                raise ValueError(f'{role} 偏置接口需要唯一接地去耦电容')
            graph.disconnect(bypass[0], node)
            cap_node = graph.new_net_id('N_bypass_interface')
            graph.add_net(NetNode(cap_node))
            graph.connect(bypass[0], cap_node)
            cap_id = graph.new_comp_id('TL_bypass_interface')
            graph.add_component(ComponentNode(cap_id, 'TL', {'W': config.FIXED_INTERFACE_WIDTH_MM,
                'L': config.FIXED_INTERFACE_LENGTH_MM, 'interface_role': f'{role}_bypass_interface'}, is_locked=True))
            graph.connect(cap_id, node)
            graph.connect(cap_id, cap_node)
        cid = graph.new_comp_id('TL_bias_interface' if kind == 'bias' else 'TL_rf_interface')
        graph.add_component(ComponentNode(cid, 'TL', {'W': config.FIXED_INTERFACE_WIDTH_MM,
            'L': config.FIXED_INTERFACE_LENGTH_MM, 'interface_role': tag}, is_locked=True))
        graph.connect(cid, node)
        graph.connect(cid, new_node)
    return graph


def create_3port_skeleton(include_bias: bool = True, seed_dimensions=None) -> CircuitGraph:
    """
    创建创新点二核心：Drain–RF–VDD 三端口最简初始一体化骨架
    遵循《算法纯粹自生长与拒斥人为干预铁律》:
    初始骨架必须为最简 1 根单主干物理骨架，绝不预制多节阶梯阻抗变换器！
    
    物理拓扑结构:
      Port 1 (P_Drain): 芯片漏极连接点 (N_drain_net)
      Port 2 (P_RF_Out): 50 Ohm 射频输出天线端口 (N_rf_out)
      Port 3 (P_VDD): 28V 稳压直流馈电端口 (N_vdd_in)
      
      内置器件:
        - C_Block: 隔直电容 (串联在 N_main_rf 与 N_rf_out 之间, 锁定)
        - C_Bypass: 射频旁路电容 (并联在 N_vdd_in 与 N_GND 之间, 锁定)
        - TL_main: 单根最简主 RF 微带线 (连接 N_drain_net 与 N_main_rf, 供算法自主裂变)
        - TL_bias: 可选偏置高阻微带线；阶段一使用 include_bias=False，由启动偏置算子接入
    """
    g = CircuitGraph("3Port_Drain_RF_VDD_Skeleton")

    # 1. 端口定义
    p_drain = ComponentNode(node_id="P_Drain", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_rf_out = ComponentNode(node_id="P_RF_Out", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_vdd = ComponentNode(node_id="P_VDD", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    g.add_component(p_drain)
    g.add_component(p_rf_out)
    g.add_component(p_vdd)

    # 2. 集中参数电容与初始微带尺寸 (参数化驱动 · 修改点 #37 物料归一化)
    try:
        import config
        from microstrip import lambda_g_mm
        import math
        cap_pn = getattr(config, "CAP_PART_NUMBER", "GRM1555C1H150GA01")
        c_block_val = float(getattr(config, "C_BLOCK_PF", 15.0))
        c_bypass_val = float(getattr(config, "C_BYPASS_PF", 15.0))
        band = getattr(config, "TARGET_BAND", (3.2, 4.3))
        f_center = math.sqrt(float(band[0]) * float(band[1]))
        # 主干单根初始骨架: 设定为约 35° 电长度 (~0.10 λg)
        w_main, l_main = seed_dimensions if seed_dimensions is not None else (initial_trunk_width_mm(is_input=False), initial_trunk_length_mm(initial_trunk_width_mm(is_input=False)))
    except Exception:
        cap_pn = "GRM1555C1H150GA01"
        c_block_val = 15.0
        c_bypass_val = 15.0
        w_main = 3.96
        l_main = 6.63

    c_block = ComponentNode(node_id="C_Block", comp_type="C", params={"C": c_block_val, "part_number": cap_pn, "package": "0402"}, is_locked=True)
    c_bypass = ComponentNode(node_id="C_Bypass", comp_type="C", params={"C": c_bypass_val, "part_number": cap_pn, "package": "0402"}, is_locked=True)
    g.add_component(c_block)
    g.add_component(c_bypass)

    # 3. 单主干种子；偏置线可由阶段一启动算子随后接入
    tl_main = ComponentNode(node_id="TL_main", comp_type="TL", params={"W": w_main, "L": l_main})
    g.add_component(tl_main)
    if include_bias:
        g.add_component(ComponentNode(node_id="TL_bias", comp_type="TL",
                                      params=initial_output_bias_params()))

    # 4. 网络连接点
    n_drain_net = NetNode("N_drain_net")
    n_main_rf = NetNode("N_main_rf")
    n_rf_out = NetNode("N_rf_out")
    n_vdd_in = NetNode("N_vdd_in")
    n_gnd = NetNode("N_GND", is_ground=True)
    g.add_net(n_drain_net)
    g.add_net(n_main_rf)
    g.add_net(n_rf_out)
    g.add_net(n_vdd_in)
    g.add_net(n_gnd)

    # 5. 拓扑连线
    g.connect("P_Drain", "N_drain_net")
    g.connect("TL_main", "N_drain_net")
    if include_bias:
        g.connect("TL_bias", "N_main_rf")

    g.connect("TL_main", "N_main_rf")
    g.connect("C_Block", "N_main_rf")
    g.connect("C_Block", "N_rf_out")
    g.connect("P_RF_Out", "N_rf_out")

    if include_bias:
        g.connect("TL_bias", "N_vdd_in")
    g.connect("P_VDD", "N_vdd_in")
    g.connect("C_Bypass", "N_vdd_in")
    g.connect("C_Bypass", "N_GND")

    g._comp_counter = 2
    g._net_counter = 5
    from network_contract import prepare_junction_geometry
    prepare_junction_geometry(g)
    return g


def create_3port_input_skeleton(include_bias: bool = True, seed_dimensions=None) -> CircuitGraph:
    """
    版本二十一: 输入匹配网络三端口自生长初始骨架 (Source–Gate–Vgs)
    严格遵循《算法纯粹自生长与拒斥人为干预铁律》:
    初始匹配骨架为最简单主干；include_bias=False时，偏置由启动算子完整构建。
    
    外围定桩 (严格对标导师工程 EFJ3 黄金实战参数 · 修改点 #37 物料归一化 · 破局点二低热损稳定网络):
      - C_Block_In = 15.0 pF (村田 GRM1555C1H150GA01 0402)
      - R_Stab = 3.0 Ohm // C_Stab = 47.0 pF (低热损稳定对, 3.75GHz 容抗 0.9Ω, 热损仅 0.25Ω)
      - C_Bypass_Gate = 15.0 pF (村田 GRM1555C1H150GA01 0402 偏置旁路)
      
    核心自生长微带:
      - TL_main: 1 根单主干微带 (连接 net_src_rf 与 net_tee11, 供算法逐步顺延阶梯生长)
      - TL_bias: 可选兼容项；主流程从空偏置接口调用一次阶梯偏置启动算子
    """
    g = CircuitGraph("3Port_Source_Gate_VGS_Skeleton")

    # 1. 三端口定义 (标准化命名)
    p_src = ComponentNode(node_id="P_Source", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_gate = ComponentNode(node_id="P_Gate", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_vgs = ComponentNode(node_id="P_VGS", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    g.add_component(p_src)
    g.add_component(p_gate)
    g.add_component(p_vgs)

    # 2. 外围安全定桩元件 (锁定不可删除 · 参数化动态注入)
    try:
        import config
        from microstrip import lambda_g_mm
        import math
        cap_pn = getattr(config, "CAP_PART_NUMBER", "GRM1555C1H150GA01")
        c_block_in_val = float(getattr(config, "IN_C_BLOCK_PF", 15.0))
        c_byp_gate_val = float(getattr(config, "IN_C_BYPASS_PF", 15.0))
        c_stab_val = float(getattr(config, "IN_C_STAB_PF", 15.0))
        r_stab_val = float(getattr(config, "IN_R_STAB_OHM", 3.0))
        band_in = getattr(config, "TARGET_BAND", (3.2, 4.3))
        f_center_in = math.sqrt(float(band_in[0]) * float(band_in[1]))
        w_main_in, l_main_in = seed_dimensions if seed_dimensions is not None else (initial_trunk_width_mm(is_input=True), initial_trunk_length_mm(initial_trunk_width_mm(is_input=True)))
        # 偏置初值: 严格定锚基波中心频点四分之一波长 (~0.250 λg, 90° 电长度)
        w_bias_in = float(getattr(config, "TL_BIAS_HIGH_Z_MIN_WIDTH_MM", 0.80))
        l_bias_in = round(lambda_g_mm(f_center_in, w_bias_in) * 0.250, 2)
    except Exception:
        cap_pn = "GRM1555C1H150GA01"
        c_block_in_val = 15.0
        c_byp_gate_val = 15.0
        c_stab_val = 15.0
        r_stab_val = 3.0
        w_main_in = 5.88
        l_main_in = 6.52
        w_bias_in = 0.80
        l_bias_in = 16.80

    c_block = ComponentNode(node_id="C_Block_In", comp_type="C", params={"C": c_block_in_val, "part_number": cap_pn, "package": "0402"}, is_locked=True)
    c_bypass = ComponentNode(node_id="C_Bypass_Gate", comp_type="C", params={"C": c_byp_gate_val, "part_number": cap_pn, "package": "0402"}, is_locked=True)
    r_stab = ComponentNode(node_id="R_Stab", comp_type="R", params={"R": r_stab_val, "package": "0402"}, is_locked=True)
    c_stab = ComponentNode(node_id="C_Stab", comp_type="C", params={"C": c_stab_val, "package": "0402"}, is_locked=True)
    g.add_component(c_block)
    g.add_component(c_bypass)
    g.add_component(r_stab)
    g.add_component(c_stab)

    # 3. 初始自生长微带 (严格 2 根微带起步, 拒斥预制阶梯初值)
    tl_main = ComponentNode(node_id="TL_main", comp_type="TL", params={"W": w_main_in, "L": l_main_in})
    g.add_component(tl_main)
    if include_bias:
        g.add_component(ComponentNode(node_id="TL_bias", comp_type="TL",
                                      params={"W": w_bias_in, "L": l_bias_in}))

    # 4. 网络连接节点
    net_src = NetNode("net_P_Source")
    net_src_rf = NetNode("net_src_rf")
    net_tee11 = NetNode("net_tee11")
    net_gate = NetNode("net_P_Gate")
    net_rc_device = NetNode("net_rc_device")
    net_vgs = NetNode("net_P_VGS")
    net_gnd = NetNode("N_GND", is_ground=True)
    
    for n in (net_src, net_src_rf, net_tee11, net_gate, net_rc_device, net_vgs, net_gnd):
        g.add_net(n)

    # 5. 拓扑物理连线
    # 源口 -> C_Block_In -> net_src_rf
    g.connect("P_Source", "net_P_Source")
    g.connect("C_Block_In", "net_P_Source")
    g.connect("C_Block_In", "net_tee11")

    # 第一根主干位于稳定 RC 与器件栅极之间。
    g.connect("TL_main", "net_rc_device")
    g.connect("TL_main", "net_P_Gate")

    # Optional legacy single-line bias; the production stage seeds this through its ladder operator.
    if include_bias:
        g.connect("TL_bias", "net_tee11")
        g.connect("TL_bias", "net_P_VGS")

    # 偏置口与旁路电容: net_P_VGS -> P_VGS & C_Bypass -> 地
    g.connect("P_VGS", "net_P_VGS")
    g.connect("C_Bypass_Gate", "net_P_VGS")
    g.connect("C_Bypass_Gate", "N_GND")

    # 栅端稳定并联 RC 对: net_tee11 -> (R_Stab // C_Stab) -> net_P_Gate
    g.connect("R_Stab", "net_tee11")
    g.connect("R_Stab", "net_rc_device")
    g.connect("C_Stab", "net_tee11")
    g.connect("C_Stab", "net_rc_device")

    # 栅口: net_P_Gate -> P_Gate
    g.connect("P_Gate", "net_P_Gate")

    g._comp_counter = 2
    g._net_counter = 6
    from network_contract import prepare_junction_geometry
    prepare_junction_geometry(g)
    return g



if __name__ == '__main__':
    skeleton = create_3port_skeleton()
    print(skeleton.summary())
