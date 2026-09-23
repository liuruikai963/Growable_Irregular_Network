# -*- coding: utf-8 -*-
"""
Circuit-Graph Representation (无向二部图电路表示)
严格复刻 IEEE T-MTT 2026 顶级论文:
'Automated Broadband Power Amplifier Design via Circuit-Graph Evolution and Layout-Aware Synthesis'
Section II-A: Circuit Graph Representation
"""

import copy
import sys
from typing import Dict, List, Optional, Set, Tuple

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
        for comp_id in self.net_to_comps.get(net_vdd, []):
            comp = self.components[comp_id]
            if comp.comp_type == 'C':
                nets = self.comp_to_nets[comp_id]
                other_net = nets[1] if nets[0] == net_vdd else nets[0]
                if self.nets[other_net].is_ground:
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


def create_initial_skeleton() -> CircuitGraph:
    """
    创建顶刊 Fig. 3 中的初始二端口骨架 (Initial Graph Skeleton)
    结构: Port1 ──► N_1 ──► TL_1 ──► N_2 ──► Port2
    """
    g = CircuitGraph("Initial_Skeleton")

    p1 = ComponentNode(node_id="P1", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p2 = ComponentNode(node_id="P2", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    g.add_component(p1)
    g.add_component(p2)

    tl_main = ComponentNode(node_id="TL_1", comp_type="TL", params={"W": 1.66, "L": 5.0})
    g.add_component(tl_main)

    n_in = NetNode("N_1")
    n_out = NetNode("N_2")
    g.add_net(n_in)
    g.add_net(n_out)

    g.connect("P1", "N_1")
    g.connect("TL_1", "N_1")
    g.connect("TL_1", "N_2")
    g.connect("P2", "N_2")

    g._comp_counter = 1
    g._net_counter = 2
    return g


def create_3port_skeleton() -> CircuitGraph:
    """
    创建创新点二核心：Drain–RF–VDD 三端口初始一体化骨架
    
    物理拓扑结构:
      Port 1 (P_Drain): 芯片漏极连接点 (N_drain_net)
      Port 2 (P_RF_Out): 50 Ohm 射频输出天线端口 (N_rf_out)
      Port 3 (P_VDD): 28V 稳压直流馈电端口 (N_vdd_in)
      
      内置器件:
        - C_Block: 15.0 pF 隔直电容 (串联在 N_main_rf 与 N_rf_out 之间, 锁定)
        - C_Bypass: 15.0 pF 射频旁路电容 (并联在 N_vdd_in 与 N_GND 之间, 锁定)
        - TL_main: 主 RF 微带线 (连接 N_drain_net 与 N_main_rf)
        - TL_bias: 偏置高阻微带线 (连接 N_drain_net 与 N_vdd_in, W=0.6mm, L=15mm)
    """
    g = CircuitGraph("3Port_Drain_RF_VDD_Skeleton")

    # 1. 端口定义
    p_drain = ComponentNode(node_id="P_Drain", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_rf_out = ComponentNode(node_id="P_RF_Out", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_vdd = ComponentNode(node_id="P_VDD", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    g.add_component(p_drain)
    g.add_component(p_rf_out)
    g.add_component(p_vdd)

    # 2. 集中参数电容
    c_block = ComponentNode(node_id="C_Block", comp_type="C", params={"C": 15.0}, is_locked=True)
    c_bypass = ComponentNode(node_id="C_Bypass", comp_type="C", params={"C": 15.0}, is_locked=True)
    g.add_component(c_block)
    g.add_component(c_bypass)

    # 3. 初始主路与偏置传输线 (最简单微带主干起步，L=16.0mm 对应 2.8GHz 约四分之一导波长)
    tl_main = ComponentNode(node_id="TL_main", comp_type="TL", params={"W": 2.20, "L": 16.0})
    tl_bias = ComponentNode(node_id="TL_bias", comp_type="TL", params={"W": 0.60, "L": 15.0})
    g.add_component(tl_main)
    g.add_component(tl_bias)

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
    # Drain 节点 (Tee Junction: 连芯片漏极、主微带线、偏置微带线)
    g.connect("P_Drain", "N_drain_net")
    g.connect("TL_main", "N_drain_net")
    g.connect("TL_bias", "N_drain_net")

    # 主 RF 路径: TL_main -> N_main_rf -> C_Block -> N_rf_out -> P_RF_Out
    g.connect("TL_main", "N_main_rf")
    g.connect("C_Block", "N_main_rf")
    g.connect("C_Block", "N_rf_out")
    g.connect("P_RF_Out", "N_rf_out")

    # VDD 偏置路径: TL_bias -> N_vdd_in -> P_VDD
    # 同时 C_Bypass 旁路接地: N_vdd_in -> C_Bypass -> N_GND
    g.connect("TL_bias", "N_vdd_in")
    g.connect("P_VDD", "N_vdd_in")
    g.connect("C_Bypass", "N_vdd_in")
    g.connect("C_Bypass", "N_GND")

    g._comp_counter = 2
    g._net_counter = 5
    return g


def create_input_skeleton() -> CircuitGraph:
    """
    版本十一 #8-B: 输入匹配网络二端口初始骨架 (Source–Gate + 栅偏置 λ/4 支路联合演化)

    物理拓扑:
      Port 1 (P_Drain): 50Ω 射频源口 (N_source)  —— 复用 netlist 生成器的 P_Drain→N_P1 映射
      Port 2 (P_RF_Out): 栅口 (N_gate)           —— 复用 P_RF_Out→N_P2 映射, 接 CGH40010F 栅极路径
      内置器件:
        - TL_main1 / TL_main2 / TL_main3: 三节阶梯主匹配微带 (源→栅逐级级联, 宽带阻抗变换)。
          初值取自 2026-09-23 MVP 实证最优 M3_long 几何 (W/L 0.65/9.5·0.50/8.5·0.38/7.5),
          该组在真实双网三频点 HB 下将高边欠驱动系统性修复 (minPAE 40.52→48.08%),
          消除"单节 λ/4 窄带匹配导致高边崩塌"的起步死区; 各节 W/L 仍交由拉马克精调与
          物理算子裂变/调谐自由演化, 非锁定模板。
        - TL_bias: 栅偏置 λ/4 高阻线 (连接 N_gate 与地, 谐波终端角色——将 VGS 交流短路到 2f₀,
                   随网络演化其接入节点/长度, 复用输出偏置的"供电-匹配"对称口径)

    栅极偏置 VGS: 电压标量直接叠加于栅节点 (N_gate)，因栅极电流≈0 不占用端口、不流经网络供电。
    二端口退化: 无 P_VDD → generate_sparam_netlist 自动仅出 P1/P2，S11 源反射 / S21 源→栅。
    """
    g = CircuitGraph("2Port_Source_Gate_MultiSec_Skeleton")

    # 1. 端口定义 (P_Drain=源, P_RF_Out=栅; 复用 netlist 的 P1/P2 映射)
    p_src = ComponentNode(node_id="P_Drain", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_gate = ComponentNode(node_id="P_RF_Out", comp_type="Port", params={"Z0": 200.0}, is_locked=True)
    g.add_component(p_src)
    g.add_component(p_gate)

    # 2. 三节阶梯主匹配 (低阻降阶阶梯: 50Ω -> 30Ω -> 18Ω -> 真实栅口 ~2.8Ω) + 栅偏置 λ/4 高阻线
    #    物理依据: 真实 CGH40010F 栅极看入复阻抗约为 2.78 + 8.20j Ω，由 50Ω 源向低阻栅极变换需渐进加宽微带
    tl_main1 = ComponentNode(node_id="TL_main1", comp_type="TL", params={"W": 1.66, "L": 5.0})
    tl_main2 = ComponentNode(node_id="TL_main2", comp_type="TL", params={"W": 3.50, "L": 4.5})
    tl_main3 = ComponentNode(node_id="TL_main3", comp_type="TL", params={"W": 6.00, "L": 4.0})
    tl_bias = ComponentNode(node_id="TL_bias", comp_type="TL", params={"W": 0.60, "L": 15.4})
    g.add_component(tl_main1)
    g.add_component(tl_main2)
    g.add_component(tl_main3)
    g.add_component(tl_bias)

    # 4. 网络连接点
    n_source = NetNode("N_source")
    n_m1 = NetNode("N_m1")
    n_m2 = NetNode("N_m2")
    n_gate = NetNode("N_gate")
    n_gnd = NetNode("N_GND", is_ground=True)   # 栅偏置 λ/4 线远端交流接地 (VGS 电压源内阻≈0 = 交流短路)
    g.add_net(n_source)
    g.add_net(n_m1)
    g.add_net(n_m2)
    g.add_net(n_gate)
    g.add_net(n_gnd)

    # 5. 拓扑连线
    # 源口 -> TL_main1 -> TL_main2 -> TL_main3 -> 栅口 (三节宽带阶梯);
    # 栅偏置 TL_bias 从 N_gate 分出接地 (λ/4 在 2f₀ 呈短路=谐波终端)
    g.connect("P_Drain", "N_source")
    g.connect("TL_main1", "N_source")
    g.connect("TL_main1", "N_m1")
    g.connect("TL_main2", "N_m1")
    g.connect("TL_main2", "N_m2")
    g.connect("TL_main3", "N_m2")
    g.connect("TL_main3", "N_gate")
    g.connect("P_RF_Out", "N_gate")
    g.connect("TL_bias", "N_gate")
    g.connect("TL_bias", "N_GND")

    g._comp_counter = 6
    g._net_counter = 5
    return g


def create_random_input_seed(tl_sections: int = 4) -> CircuitGraph:
    """
    版本十一 #迭代02: 停滞注入 —— 随机多段输入初始种子 (用于精英锁死打破)
    生成 N 节级联主匹配 + 栅偏置 λ/4 谐波终端，给随机化初始长度宽度。
    
    参数: tl_sections: 主匹配阶梯节数 (3-7，对应总 TL 数含偏置 = tl_sections+1)
    返回: 随机初始化的输入二端口 CircuitGraph
    """
    import random
    g = CircuitGraph(f"RandomInput_{tl_sections}Sec_Seed")

    # 1. 端口定义 (源+栅口)
    p_src = ComponentNode(node_id="P_Drain", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_gate = ComponentNode(node_id="P_RF_Out", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    g.add_component(p_src)
    g.add_component(p_gate)

    # 2. 主匹配: 从源端向栅端渐变加宽 (50Ω 源端 W~1.66mm -> 栅端低阻 W~4.0~6.5mm)
    tl_list = []
    for s_idx in range(tl_sections):
        frac = s_idx / max(tl_sections - 1, 1)
        w_base = 1.66 + 3.84 * frac   # 1.66 (50Ω) → 5.50 (~22Ω)
        w = w_base + random.uniform(-0.35, 0.35)
        w = max(min(w, 8.0), 0.8)     # 制造可行物理边界
        l = random.uniform(3.0, 7.0)
        tl = ComponentNode(node_id=f"TL_main{s_idx+1}", comp_type="TL", params={"W": round(w, 3), "L": round(l, 3)})
        tl_list.append(tl)
        g.add_component(tl)

    # 3. 栅偏置 λ/4 谐波终端
    w_b = 0.60 + random.uniform(-0.15, 0.15)
    l_b = 15.4 + random.uniform(-2.5, 2.5)  # 中心 15.4mm ±2.5
    tl_bias = ComponentNode(node_id="TL_bias", comp_type="TL", params={"W": round(w_b, 3), "L": round(l_b, 3)})
    g.add_component(tl_bias)

    # 4. 网络节点
    n_source = NetNode("N_source")
    g.add_net(n_source)
    g.connect("P_Drain", "N_source")
    prev_net = n_source
    # 级联主匹配: 源 -> TL1 -> N1 -> TL2 -> N2 -> ... -> TLn -> N_gate
    for s_idx, tl in enumerate(tl_list):
        if s_idx == len(tl_list) - 1:
            curr_net = NetNode("N_gate")
        else:
            curr_net = NetNode(f"N_m{s_idx+1}")
        g.add_net(curr_net)
        g.connect(tl.node_id, prev_net.net_id)
        g.connect(tl.node_id, curr_net.net_id)
        prev_net = curr_net

    n_gnd = NetNode("N_GND", is_ground=True)
    g.add_net(n_gnd)
    g.connect("TL_bias", "N_gate")
    g.connect("TL_bias", "N_GND")
    g.connect("P_RF_Out", "N_gate")

    # 计数器
    g._comp_counter = 2 + len(tl_list) + 1  # 端口+TL+偏置
    g._net_counter = 1 + len(tl_list) + 1  # 源 + 中间节点 + 地
    return g


def create_chebyshev_seed(sections: int = 3, trap_type: str = "mcross") -> CircuitGraph:
    """
    版本六核心先验注入: 切比雪夫阶梯阻抗变换 + 谐波陷阱黄金初始种子网络
    
    参数:
      sections: 主干阶梯节数 (3 或 4)
      trap_type: "mcross" (MCROSS 对称双支节), "single" (单支节陷阱), "none" (纯阶梯)
    规模:
      3节 + single trap = 5 根微带
      3节 + mcross trap = 6 根微带
      4节 + mcross trap = 7 根微带
    """
    g = CircuitGraph(f"Chebyshev_{sections}Sec_{trap_type}_Seed")

    # 1. 端口定义
    p_drain = ComponentNode(node_id="P_Drain", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_rf_out = ComponentNode(node_id="P_RF_Out", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    p_vdd = ComponentNode(node_id="P_VDD", comp_type="Port", params={"Z0": 50.0}, is_locked=True)
    g.add_component(p_drain)
    g.add_component(p_rf_out)
    g.add_component(p_vdd)

    # 2. 集中参数电容 (满足 I_DC-Block 与 I_RF-Bypass)
    c_block = ComponentNode(node_id="C_Block", comp_type="C", params={"C": 15.0}, is_locked=True)
    c_bypass = ComponentNode(node_id="C_Bypass", comp_type="C", params={"C": 15.0}, is_locked=True)
    g.add_component(c_block)
    g.add_component(c_bypass)

    # 3. 直流偏置微带线 (满足 I_DC-Pass)
    tl_bias = ComponentNode(node_id="TL_bias", comp_type="TL", params={"W": 0.60, "L": 15.0})
    g.add_component(tl_bias)

    # 4. 网络节点
    n_drain_net = NetNode("N_drain_net")
    n_vdd_in = NetNode("N_vdd_in")
    n_gnd = NetNode("N_GND", is_ground=True)
    n_rf_out = NetNode("N_rf_out")
    g.add_net(n_drain_net)
    g.add_net(n_vdd_in)
    g.add_net(n_gnd)
    g.add_net(n_rf_out)

    # 连接端口与偏置通道
    g.connect("P_Drain", "N_drain_net")
    g.connect("TL_bias", "N_drain_net")
    g.connect("TL_bias", "N_vdd_in")
    g.connect("P_VDD", "N_vdd_in")
    g.connect("C_Bypass", "N_vdd_in")
    g.connect("C_Bypass", "N_GND")

    # 5. 主干切比雪夫阶梯阻抗段 (从 Drain 端的低阻渐变至 50 欧姆)
    if sections == 4:
        step_widths = [3.8, 2.8, 2.0, 1.66]
        step_lengths = [3.8, 4.2, 4.2, 4.0]
    else:
        step_widths = [3.6, 2.4, 1.66]
        step_lengths = [4.2, 4.5, 4.2]

    curr_net = "N_drain_net"
    step_net_ids = []
    for s_idx in range(sections):
        tl_id = f"TL_step_{s_idx+1}"
        w_val = step_widths[s_idx]
        l_val = step_lengths[s_idx]
        tl_comp = ComponentNode(node_id=tl_id, comp_type="TL", params={"W": w_val, "L": l_val})
        g.add_component(tl_comp)

        next_net = f"N_step_{s_idx+1}" if s_idx < sections - 1 else "N_rf_pre_block"
        g.add_net(NetNode(next_net))
        g.connect(tl_id, curr_net)
        g.connect(tl_id, next_net)
        step_net_ids.append(next_net)
        curr_net = next_net

    # 隔直电容接入输出
    g.connect("C_Block", "N_rf_pre_block")
    g.connect("C_Block", "N_rf_out")
    g.connect("P_RF_Out", "N_rf_out")

    # 6. 谐波陷阱枝节挂载 (挂载在第 1 级阶梯节点 N_step_1 上)
    trap_net = "N_step_1"
    if trap_type == "single":
        trap_w = 1.80
        trap_l = 7.70
        tl_trap = ComponentNode(node_id="TL_trap", comp_type="TL", params={"W": trap_w, "L": trap_l})
        g.add_component(tl_trap)
        n_trap_open = NetNode("N_trap_open")
        g.add_net(n_trap_open)
        g.connect("TL_trap", trap_net)
        g.connect("TL_trap", "N_trap_open")
    elif trap_type == "mcross":
        stub_w = 1.20
        stub_l = 7.70
        tl_top = ComponentNode(node_id="TL_dstub_top", comp_type="TL", params={"W": stub_w, "L": stub_l})
        tl_bot = ComponentNode(node_id="TL_dstub_bot", comp_type="TL", params={"W": stub_w, "L": stub_l})
        g.add_component(tl_top)
        g.add_component(tl_bot)
        n_open_top = NetNode("N_open_top")
        n_open_bot = NetNode("N_open_bot")
        g.add_net(n_open_top)
        g.add_net(n_open_bot)
        g.connect("TL_dstub_top", trap_net)
        g.connect("TL_dstub_top", "N_open_top")
        g.connect("TL_dstub_bot", trap_net)
        g.connect("TL_dstub_bot", "N_open_bot")

    g._comp_counter = 10
    g._net_counter = 10
    return g


if __name__ == '__main__':
    skeleton = create_3port_skeleton()
    print(skeleton.summary())
    s5 = create_chebyshev_seed(sections=3, trap_type="single")
    print(s5.summary())
    s6 = create_chebyshev_seed(sections=3, trap_type="mcross")
    print(s6.summary())