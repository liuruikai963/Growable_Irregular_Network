# -*- coding: utf-8 -*-
"""
Physics-Guided Growth and Pruning Operators (物理敏感度与非线性态导向的自适应生长与剪枝算子)
创新点一核心落地模块:
1. 阻抗矢量与感容失配导向生长 (Impedance-Guided Growth)
2. 二次谐波 Class-F 短路陷阱导向生长 (Harmonic-Trap Growth, ~lambda/4 @ 4.8 GHz)
3. 射频能流死区与开路盲肠识别剪枝 (Dead-Zone Aware Pruning)
4. 直流大电流通路与主射频通路的绝对免死保护 (Invariant-Protected Immunity)
"""

import math
import random
import sys
from typing import Dict, List, Optional, Tuple

from circuit_graph import CircuitGraph, ComponentNode, NetNode

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# 微带线物理约束 (放宽至 15.0 mm 对齐导师 EFJ3 14.74mm 强力降阻实测)
W_MIN, W_MAX = 0.3, 15.0      # 微带线宽度 W 范围 (mm)
L_MIN, L_MAX = 0.5, 25.0      # 微带线长度 L 范围 (mm)
MAX_NET_DEGREE = 4            # 最大节点度数 (Cross 十字交叉)

# 2.0 ~ 3.6 GHz 超宽带导波长参考 (Rogers 4350B, Er=3.66, H=0.762mm)
# 动态读取 config 中的频段与几何物理参数
try:
    import config
    _target_band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
    _f_start = getattr(config, 'F_START', 2.8)
    _f_stop = getattr(config, 'F_STOP', 4.8)
except Exception:
    _target_band = (3.2, 4.3)
    _f_start = 2.8
    _f_stop = 4.8

_f_c = (_target_band[0] + _target_band[1]) / 2.0
F_2F0_CENTER = _f_c * 2.0
F_2F0_HIGH_EDGE = _target_band[1] * 2.0
F_2F0_LOW_EDGE = _target_band[0] * 2.0

import json
import os
import sys

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(CORE_DIR)
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
if MY_OPT_DIR not in sys.path:
    sys.path.insert(0, MY_OPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

TRAJECTORY_FILE = os.path.join(CORE_DIR, "broadband_zopt_trajectory.json")

# 版本十九 #74C: 轨迹一律经签名守卫校验 (工况一致 + 覆盖带内两端 + 网格 <=1Ω),
# 校验不通过则自动重扫、重扫失败硬失败; 严禁此处静默沿用未校验的旧目标。
_BROADBAND_TRAJECTORY = None


def _inductive_compensation_threshold(z_in_re: float) -> float:
    """
    感抗补偿触发阈值 (自洽物理判据, 不依赖任何目标轨迹查表)。

    物理依据: 并联电容补偿的意义在于抵消网络呈现的"高 Q 感抗"——即虚部相对实部占主导。
    故阈值取 Q=0.5 (X > R/2) 与 4 Ω 绝对下限之较大者:
      - Q=0.5 随网络自身实部缩放, 大量级阻抗下自动放宽, 不会误触发;
      - 4 Ω 下限用于在近匹配区 (R 小) 抑制数值噪声引起的无效挂载。
    """
    return max(4.0, 0.5 * abs(float(z_in_re)))


def classify_mismatch_profile(
    s11_complex: List[complex],
    target_band: Optional[Tuple[float, float]] = None
) -> str:
    """
    带内失配光谱画像函数: 输入全带复数 S11 + 目标频段，输出失配画像类别。
    驱动生长路由定向，替代"随机/固定顺序"决策:
      - 'FLAT'   : 全带平坦失配(整体偏高且平缓) -> 级联阻抗变换阶数不足 -> 裂主干成多级阶梯
      - 'EDGE'   : 边缘翘起(高/低频失配明显大于中心) -> 边界自由度不足 -> 加边缘支节
      - 'SPIKE'  : 单点尖峰(局部强谐振/谐波泄漏) -> 波形畸变 -> 出 λ/4 谐波陷阱
      - 'GOOD'   : 带内深度匹配良好(平均反射优于 -17 dB 且起伏平缓) -> 转剪枝/精调
    """
    if not s11_complex or len(s11_complex) < 4:
        return 'FLAT'

    if target_band is None:
        try:
            import config
            target_band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
        except Exception:
            target_band = (3.2, 4.3)

    try:
        import config
        f_scan_start = getattr(config, 'F_START', 2.8)
        f_scan_stop = getattr(config, 'F_STOP', 4.8)
    except Exception:
        f_scan_start = 2.8
        f_scan_stop = 4.8

    mags = [abs(s) for s in s11_complex]
    n = len(mags)
    hz_lo, hz_hi = target_band

    # 依目标频段在完整扫描中定位带内窗口
    freq_span = max(0.1, f_scan_stop - f_scan_start)
    idx_lo = max(0, int(round((hz_lo - f_scan_start) / (freq_span / max(1, n - 1)))))
    idx_hi = min(n - 1, int(round((hz_hi - f_scan_start) / (freq_span / max(1, n - 1)))))
    band = mags[idx_lo:idx_hi + 1]
    if len(band) < 3:
        return 'FLAT'

    band_mean = sum(band) / len(band)
    center = band[len(band) // 2]
    edge_mean = (band[0] + band[-1]) / 2.0
    spread = max(band) - min(band)

    # 1. 判定单点尖峰: 带内最大与邻域均值差异明显 (强谐波失配或谐振突变)
    peak = max(band)
    peak_idx = band.index(peak)
    neigh = band[max(0, peak_idx - 1):peak_idx] + band[peak_idx + 1:min(len(band), peak_idx + 2)]
    if neigh and peak > sum(neigh) / len(neigh) + 0.10 and peak > band_mean + 0.12:
        return 'SPIKE'

    # 2. 判定边缘翘起: 两端平均明显高于中心(带宽两端失配收缩)
    if edge_mean > center + 0.05 and edge_mean > 0.15:
        return 'EDGE'

    # 3. 判定全带深度匹配 (GOOD):
    # 微波工程中 |S11| <= 0.14 对应 -17.1 dB，且最大反射不超过 0.20 (-14.0 dB)
    if band_mean <= 0.14 and peak <= 0.20:
        return 'GOOD'

    # 4. 全带平坦失配 (FLAT):
    # 只要未达到 GOOD 且起伏平缓，或者平均反射偏高 (典型单段/少段微带阶数不足)，坚决归为 FLAT
    return 'FLAT'


def get_protected_components(graph: CircuitGraph) -> set:
    """
    图拓扑不变量绝对保护识别:
    利用图论算法提取 VDD->Drain 直流偏置主路以及 Drain->RF 主射频通路上的所有元件，
    赋予绝对免死权，禁止被任何剪枝算子删除！
    """
    protected = set()
    
    # 锁定所有非微带元件、锁定元件以及所有偏置扼流线 (TL_bias / VDD 偏置线，禁止剪除直流通道)
    for c_id, comp in graph.components.items():
        if comp.comp_type != 'TL' or comp.is_locked or 'bias' in c_id.lower():
            protected.add(c_id)
            
    # 提取 VDD (N_P3) 到 Drain (N_P1) 的直流通道 (绝对免死保护)
    dc_path = graph.get_dc_path_components()
    if dc_path:
        for c_id in dc_path:
            protected.add(c_id)
            
    return protected



def co_tune_adjacent_microstrips(graph: CircuitGraph, net_id: str):
    """
    伴生局域微调 (Co-Evolutionary Fine-Tuning):
    当新微带长出在 net_id 处时，对挂载在该节点上的已有相邻微带参数进行轻微协同微调 (±5%~10%)，
    消除新生未调阶梯引起的剧烈瞬态失配，破除贪婪早熟抹杀。
    """
    comps = graph.net_to_comps.get(net_id, [])
    for c_id in comps:
        comp = graph.components.get(c_id)
        if comp and comp.comp_type == 'TL' and not comp.is_locked:
            old_w = comp.params.get('W', 1.66)
            old_l = comp.params.get('L', 5.0)
            factor_w = random.uniform(0.95, 1.05)
            factor_l = random.uniform(0.95, 1.05)
            comp.params['W'] = round(max(W_MIN, min(W_MAX, old_w * factor_w)), 3)
            comp.params['L'] = round(max(L_MIN, min(L_MAX, old_l * factor_l)), 3)




def _extract_growth_features(graph: CircuitGraph):
    """提取主干裂变与支路生长两独立算子共用的网络特征（版本九，避免重复扫描）"""
    has_harmonic_stub = any(
        ('dstub' in c_id.lower() or 'trap' in c_id.lower() or 'top' in c_id.lower() or 'bot' in c_id.lower())
        for c_id in graph.components
    )
    # 物理合法支路挂载节点: 必须是主射频通路上的节点，绝不能是开路端(open)或外接端口(P2/P3/gnd)
    rf_main_comps = graph.get_rf_main_path_components()
    main_nets = set()
    for c_id in rf_main_comps:
        for nid in graph.comp_to_nets.get(c_id, []):
            if not nid.startswith('N_open') and 'open' not in nid.lower() and nid not in ('N_P2', 'N_P3', 'N_gnd'):
                main_nets.add(nid)
    low_deg_nets = [
        n_id for n_id in main_nets
        if len(graph.net_to_comps.get(n_id, [])) <= 3
    ]
    if not low_deg_nets and 'N_P1' in graph.nets:
        low_deg_nets = ['N_P1']

    series_tl_keys = []
    for c_id in rf_main_comps:
        comp = graph.components.get(c_id)
        if comp and comp.comp_type == 'TL' and not comp.is_locked:
            if 'dstub' not in c_id.lower() and 'trap' not in c_id.lower() and 'bias' not in c_id.lower():
                if comp.params.get('L', 0.0) >= 0.8:
                    series_tl_keys.append(c_id)

    # 长段优先裂变: 总是切分"当前最长"的串联段，段长自动均衡 → 生成多级均匀阶梯
    series_tl_keys.sort(key=lambda c_id: graph.components[c_id].params.get('L', 0.0), reverse=True)
    return has_harmonic_stub, low_deg_nets, series_tl_keys


def _can_split_series_segment(graph: CircuitGraph, target_tl_id: Optional[str] = None) -> bool:
    """
    物理制造合法性检查 (遵循《算法纯粹自生长与拒斥人为干预铁律》):
    基于主射频通路追踪，只要存在位于主射频通路上的非锁定微带且长度 >= 0.8 mm，即允许裂变。
    确保切分后的微带满足 PCB 制造物理下限 (0.4 mm)，绝不为裂变而裂变。
    若指定 target_tl_id，则仅针对该元件进行检查。
    """
    rf_main_comps = graph.get_rf_main_path_components()
    if target_tl_id is not None:
        if target_tl_id not in rf_main_comps:
            return False
        comp = graph.components.get(target_tl_id)
        if comp and comp.comp_type == 'TL' and not comp.is_locked:
            return ('dstub' not in target_tl_id.lower() and 'trap' not in target_tl_id.lower() 
                    and 'bias' not in target_tl_id.lower() and comp.params.get('L', 0.0) >= 0.8)
        return False

    for c_id in rf_main_comps:
        comp = graph.components.get(c_id)
        if comp and comp.comp_type == 'TL' and not comp.is_locked:
            if 'dstub' not in c_id.lower() and 'trap' not in c_id.lower() and 'bias' not in c_id.lower():
                if comp.params.get('L', 0.0) >= 0.8:
                    return True
    return False

# 别名兼容，杜绝未定义异常
_has_long_series_segment = _can_split_series_segment


def op_split_main(
    graph: CircuitGraph,
    generation: int = 1,
    mismatch_profile: str = 'FLAT',
    spike_stuck: bool = False,
    target_tl_id: Optional[str] = None,
    split_ratio: Optional[float] = None,
    allow_length_expansion: bool = True
) -> Tuple[bool, str]:
    """
    独立算子 1: 主干阶梯裂变与自适应物理生长 (遵循《算法纯粹自生长与拒斥人为干预铁律》)
    严格保证沿 Drain->RF 信号流向实现单调阻抗阶梯过渡 (宽微带/低阻 -> 窄微带/50Ω).
    【物理生长升级】: 当主干总物理长度尚未达到 Bode-Fano 增益带宽理论综合需求 (~28-31mm) 时,
    允许在裂变时按阻抗变换电长度自适应适度延展, 彻底打破历史 11.5mm 恒长锁死瓶颈!
    """
    _, _, series_tl_keys = _extract_growth_features(graph)
    if not series_tl_keys or not _can_split_series_segment(graph, target_tl_id):
        return False, "无主干可裂(缺串联段或微带已达可制造下限)"

    if target_tl_id and target_tl_id in series_tl_keys:
        chosen_tl_id = target_tl_id
    else:
        chosen_tl_id = series_tl_keys[0]

    old_tl = graph.components[chosen_tl_id]
    nets = graph.comp_to_nets.get(chosen_tl_id, [])
    if len(nets) != 2:
        return False, "串联段端口异常"
    net_0, net_1 = nets[0], nets[1]

    # 区分网络类型与晶体管低阻抗锚点节点 (物理阶梯单调阻抗渐变律)
    is_input = ('N_gate' in graph.nets or 'N_source' in graph.nets or 'P_VDD' not in graph.components)
    if is_input:
        anchor_transistor = 'N_gate' if 'N_gate' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
        w_cap_limit = 9.0  # 规则 #35: 输入网络宽度安全限 W <= 9.0mm
    else:
        anchor_transistor = 'N_drain_net' if 'N_drain_net' in graph.nets else ('N_P1' if 'N_P1' in graph.nets else 'N_drain')
        w_cap_limit = 9.37 # 低阻微带安全上限 9.37mm, 限制在安全单模范围内

    # 利用 BFS 拓扑距离判定哪端靠近管芯低阻抗端 (anchor_transistor)
    dist = {anchor_transistor: 0}
    q = [anchor_transistor]
    while q:
        cur = q.pop(0)
        d = dist[cur]
        for c_id in graph.net_to_comps.get(cur, []):
            for nxt in graph.comp_to_nets.get(c_id, []):
                if nxt not in dist:
                    dist[nxt] = d + 1
                    q.append(nxt)

    d0 = dist.get(net_0, 999)
    d1 = dist.get(net_1, 999)
    if d0 <= d1:
        net_core, net_sys = net_0, net_1
    else:
        net_core, net_sys = net_1, net_0

    old_l = old_tl.params.get('L', 5.0)
    old_w = old_tl.params.get('W', 1.66)

    # 计算当前主干微带总长度
    total_trunk_len = sum(graph.components[c].params.get('L', 0.0) for c in series_tl_keys if c in graph.components)

    s_ratio = split_ratio if split_ratio is not None else random.uniform(0.40, 0.60)

    # 自适应物理延展 (Adaptive Length Expansion):
    # 若总长 < 26.0mm (理论目标 31.08mm), 裂变时允许长度向各自的 λg/4 初值生长 (单节上限 15mm, 总长上限 32mm)
    if allow_length_expansion and total_trunk_len < 26.0:
        expand_factor = random.uniform(1.15, 1.45)
        l_core = max(0.8, min(14.5, round(old_l * s_ratio * expand_factor, 3)))
        l_sys = max(0.8, min(14.5, round(old_l * (1.0 - s_ratio) * expand_factor, 3)))
    else:
        l_core = max(0.4, round(old_l * s_ratio, 3))
        l_sys = max(0.4, round(old_l - l_core, 3))

    # 物理阶梯单调阻抗渐变律:
    # 靠近管芯端阻抗极低 (微带更宽以变换阻抗，目标 Z_core ~ 13.5Ω, 对应 W~4.5-9.0mm)
    # 靠近系统端口端阻抗向 50Ω 过渡 (对应 1.66-4.2mm, 微带更窄)
    w_core = min(w_cap_limit, max(2.5, round(old_w * random.uniform(1.10, 1.40), 3)))
    w_sys = max(W_MIN, min(w_core - 0.2, round(old_w * random.uniform(0.70, 0.95), 3)))

    old_tl.params['L'] = l_core
    old_tl.params['W'] = w_core
    old_tl.birth_generation = generation

    mid_net_id = graph.new_net_id("N_step")
    mid_net = NetNode(mid_net_id)
    graph.add_net(mid_net)

    new_tl_id = graph.new_comp_id("TL_ser")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": w_sys, "L": l_sys}, birth_generation=generation)
    graph.add_component(new_tl)

    # 拓扑重新连接: net_core --- [old_tl] --- mid_net_id --- [new_tl] --- net_sys
    graph.disconnect(chosen_tl_id, net_sys)
    graph.connect(chosen_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, net_sys)

    tag = "输入源-栅" if is_input else "输出漏极-RF"
    return True, f"主干阶梯生长[{tag}](W_core={w_core:.2f}/L={l_core:.2f} + W_sys={w_sys:.2f}/L={l_sys:.2f} @{mid_net_id} Gen{generation})"


def _add_foster_series_inductance(graph: CircuitGraph, net_id: str, generation: int) -> str:
    """
    Foster 共生补偿 (版本十六 #50 形态B 配套):
    并联开路支节在基波呈容性位抗, 此处同步在挂载节点所在的相邻串联主干微带上收窄线宽,
    等效引入等量串联感抗, 抵消支节的基波容抗, 避免破坏基波匹配。返回补偿描述; 无可用串联段返回空串。
    """
    for c_id in graph.net_to_comps.get(net_id, []):
        comp = graph.components.get(c_id)
        if not (comp and comp.comp_type == 'TL'):
            continue
        if comp.is_locked:
            continue
        if len(graph.comp_to_nets.get(c_id, [])) != 2:
            continue  # 仅挑串联段 (degree 2), 不碰开路支节本身
        old_w = comp.params.get('W', 1.66)
        # 版本十六 #50二期: Foster 补偿力度 0.78 -> 0.60, 更强抵消长支节基波容抗, 提升形态B胜出空间
        if old_w > W_MIN * 1.6:
            comp.params['W'] = round(max(W_MIN, old_w * 0.60), 3)
            comp.birth_generation = generation
            return f"+Foster串联感抗(主干{c_id}收窄W→{comp.params['W']:.2f})"
    return ""


def op_grow_shunt(
    graph: CircuitGraph,
    generation: int = 1,
    freq_ghz: float = 2.8,
    z_in_re: float = 14.0,
    z_in_im: float = 8.0,
    harmonic_trap_needed: bool = False,
    mismatch_profile: str = 'FLAT',
    bias_dual_stage: bool = False,
    z_drain_h2_ohm: Optional[float] = None,
    form: str = 'A',
    allow_independent_stub: bool = False
) -> Tuple[bool, str]:
    """
    独立算子 2: 支路/谐波/感抗补偿生长（版本九——与主干裂变解耦为两个独立概率算子）
    覆盖原分支 B(谐波/双支节)、策略3(感抗补偿)、策略4(兜底谐波陷阱)。
    【版本十六 #50】谐波支节引入 形态竞争 (form='A' 加宽低Q / 'B' Foster共生),
    且严格遵循 诊断驱动先后: 独立谐波支节仅当 偏置双节低Q已就位(bias_dual_stage)
    且 |Z_drain(2f0)| 仍 > 5Ω 时才触发, 否则优先交回偏置双节压Q短路 2f0。
    【版本十九 #74C】废除 Ropt 轨迹代理触发 (见 #67), 感抗补偿改由网络自身 Q 值自洽推导。
    """
    x_target = _inductive_compensation_threshold(z_in_re)
    has_harmonic_stub, low_deg_nets, series_tl_keys = _extract_growth_features(graph)
    if not low_deg_nets:
        return False, "无低度节点可挂支路"

    # 区分输入二端口与输出三端口节点优先级:
    is_3port = any(c in graph.components for c in ('P_VDD', 'P3', 'Port_VDD'))
    if is_3port:
        # 输出网络: 谐波陷阱必须挂载在靠近漏极 Drain (N_P1) 的第一级内部行波节点上 (如 N_step_1)
        def _out_net_rank(n):
            if "N_step" in n or "step" in n:
                return 0
            elif "N_main" in n or n == "N_P1":
                return 1
            else:
                return 2
        low_deg_nets.sort(key=_out_net_rank)
    else:
        # 输入网络: 优先在近栅极节点 (N_gate, N_m2, N_step) 挂载补偿与谐波支节
        low_deg_nets.sort(key=lambda n: 0 if ("N_m2" in n or "N_gate" in n or "N_step" in n) else (1 if "N_main" in n or n == "N_P1" else 2))
    target_net = low_deg_nets[0]

    # 谐波支节触发 (版本十一 #17): HB 反哺 / SPIKE 画像 / 尚无任何支节且主干存在长段(>λg0/4)。
    # 【版本十六 #50 诊断驱动严格先后】独立谐波支节仅当 偏置双节低Q已就位 且 |Z_drain(2f0)| 仍 > 5Ω 才触发;
    # 否则交回偏置双节压Q优先, 避免在偏置双节尚未压Q时过早长出冗余独立支节(元件冗余 + 基波寄生容抗)。
    needs_default_stub = (not has_harmonic_stub) and _can_split_series_segment(graph)
    needs_harmonic = harmonic_trap_needed or (mismatch_profile == 'SPIKE') or needs_default_stub

    if needs_harmonic:
        # 【版本十七 #54 逃生阀放行】偏置优先次序保留为"默认物理次序": 偏置双节未就位时默认不挂独立支节。
        # 但柳锐凯 2026-09-26 明确决策: 偏置试 N 次仍压不下 2f0 时放行独立谐波支节。
        # 故此处由 allow_independent_stub 显式放行 (v17 输出侧置 True), 旧脚本默认 False 行为不变。
        if not bias_dual_stage and not allow_independent_stub:
            return False, "偏置双节低Q优先：先由偏置双节压Q短路2f0，再评估独立支节"
        if z_drain_h2_ohm is not None and z_drain_h2_ohm <= 5.0:
            return False, f"|Z_drain(2f0)|={z_drain_h2_ohm:.1f}Ω≤5Ω 2f0已短路，无需独立支节"

        if form == 'A':
            # 形态A: 加宽低Q开路支节 —— 宽线大幅压 Q, 把 2f0 虚短路带宽从窄带展宽至 3.6~7.2 GHz,
            # 长度按目标阻抗谱反推 (版本十七 #53): 以最低频 2f0=3.6GHz λ/4≈13.6mm 反推钳入 (9.0,14.5)。
            w_derive, l_derive = derive_harmonic_stub_dimensions(
                target_h2_ohm=4.0, mode='A', freq_ghz=freq_ghz, angle_window_deg=30.0)
            form_w = w_derive
            form_l = l_derive
            new_id = graph.new_comp_id("TL_trap_lowQ")
            graph.add_component(ComponentNode(new_id, "TL", params={"W": form_w, "L": form_l}, birth_generation=generation))
            open_n = graph.new_net_id("N_open_lowQ")
            graph.add_net(NetNode(open_n))
            graph.connect(new_id, target_net)
            graph.connect(new_id, open_n)
            return True, f"谐波形态A加宽低Q支节(W={form_w:.2f}/L={form_l:.2f} @{target_net} Gen{generation})"

        # 形态B: Foster 共生 —— 开路谐波支节 + 同步在相邻串联主干引入等量串联感抗,
        # 抵消并联支节在基波引入的容性位抗, 保住基波匹配不被破坏。
        # #50二期: 长度从 (7.8,8.6) 扩展到 (9.0,13.0) 覆盖低频2f0, 配合加强的Foster(0.60)补偿基波容抗。
        # #53: 长度按目标阻抗谱反推 (freq_ghz 谐波导向)。
        w_derive2, l_derive2 = derive_harmonic_stub_dimensions(
            target_h2_ohm=4.0, mode='B', freq_ghz=freq_ghz, angle_window_deg=30.0)
        stub_w = w_derive2
        stub_l = l_derive2
        f_id = graph.new_comp_id("TL_trap_foster")
        graph.add_component(ComponentNode(f_id, "TL", params={"W": stub_w, "L": stub_l}, birth_generation=generation))
        f_open = graph.new_net_id("N_open_foster")
        graph.add_net(NetNode(f_open))
        graph.connect(f_id, target_net)
        graph.connect(f_id, f_open)

        foster_msg = _add_foster_series_inductance(graph, target_net, generation)
        return True, f"谐波形态B Foster共生支节(W={stub_w:.2f}/L={stub_l:.2f}{foster_msg} @{target_net} Gen{generation})"

    # 感抗过大 -> 生长低阻抗并联微带电容 (宽微带、中短长度)
    if z_in_im > (x_target + 4.0):
        cap_w = round(random.uniform(2.5, 5.5), 3)
        cap_l = round(random.uniform(2.5, 7.0), 3)
        new_tl_id = graph.new_comp_id("TL_shuntC")
        new_tl = ComponentNode(new_tl_id, "TL", params={"W": cap_w, "L": cap_l}, birth_generation=generation)
        graph.add_component(new_tl)
        new_open_net_id = graph.new_net_id("N_cap_open")
        graph.add_net(NetNode(new_open_net_id))
        graph.connect(new_tl_id, target_net)
        graph.connect(new_tl_id, new_open_net_id)
        return True, f"感抗补偿并联电容(W={cap_w:.2f}/L={cap_l:.2f} @{target_net} Gen{generation})"

    # 兜底单支节谐波陷阱
    stub_w = round(random.uniform(1.2, 3.2), 3)
    stub_l = round(random.uniform(HARMONIC_L_RANGE[0], HARMONIC_L_RANGE[1]), 3)
    new_tl_id = graph.new_comp_id("TL_trap")
    graph.add_component(ComponentNode(new_tl_id, "TL", params={"W": stub_w, "L": stub_l}, birth_generation=generation))
    new_open_id = graph.new_net_id("N_open")
    graph.add_net(NetNode(new_open_id))
    graph.connect(new_tl_id, target_net)
    graph.connect(new_tl_id, new_open_id)
    return True, f"兜底谐波陷阱(W={stub_w:.2f}/L={stub_l:.2f} Gen{generation})"


def op_physics_guided_prune(graph: CircuitGraph, generation: int = 1) -> Tuple[bool, str]:
    """
    物理死区与开路盲肠识别剪枝算子:
    1. 提取所有开路枝节 (一端度数为 1 的悬空微带)
    2. 严格核验图拓扑不变量：排除 VDD 供电大电流通道与主路元件 (享有绝对免死权)
    3. 优化二【新生枝节幼苗保护】：新长出不足 2 代的微带线拥有免死金牌，破除贪婪早熟锁死
    4. 核心物理免疫【谐波陷阱绝对保护】：电路中的 MCROSS 对称双支节与 2f0 谐波陷阱享受绝对免死权，严禁误剪！
    5. 仅对极短无用微带 (L < 1.2mm) 或非谐波盲肠支路进行精准切除
    注：无微带规模硬下限；结构安全由二部图规则与三重不变量硬约束保证 (回滚保护)
    """
    protected = get_protected_components(graph)
    
    # 统计当前存活的谐波陷阱数量
    total_harm_stubs = sum(
        1 for k in graph.components
        if any(h in k.lower() for h in ['dstub', 'trap', 'harm', 'top', 'bot'])
    )

    stub_candidates = []
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL' and c_id not in protected:
            # 幼苗免死保护期：刚长出不足 2 代的微带线严禁切除，给予参数充分打磨时间
            birth_gen = getattr(comp, 'birth_generation', 0)
            if (generation - birth_gen) < 2:
                continue

            # 核心物理免疫: 若当前谐波陷阱/对称支节 <= 2 根，严禁切除！保证 Class-F 波形整形不受破坏
            is_harmonic = any(h in c_id.lower() for h in ['dstub', 'trap', 'harm', 'top', 'bot'])
            if is_harmonic and total_harm_stubs <= 2:
                continue

            nets = graph.comp_to_nets.get(c_id, [])
            if len(nets) == 2:
                deg0 = len(graph.net_to_comps.get(nets[0], []))
                deg1 = len(graph.net_to_comps.get(nets[1], []))
                # 其中一端是孤立悬空开路端
                if deg0 == 1 or deg1 == 1:
                    open_net = nets[0] if deg0 == 1 else nets[1]
                    stub_candidates.append((c_id, open_net, comp))

    if not stub_candidates:
        return False, "无合法可剪枝枝节(受不变量、谐波陷阱或幼苗免死保护)"

    # 剪枝优先级评分: 长度极短的电磁死区/盲肠枝节 (L < 1.2mm) 拥有极高剪枝权重，其余按长度降序
    scored_stubs = []
    for c_id, open_net, comp in stub_candidates:
        length = comp.params.get('L', 5.0)
        # 碎线短盲肠 (可制造性/电磁死区) 得分极高，必须剪除
        score = 10.0 if length < 1.2 else 1.0
        scored_stubs.append((score, c_id, open_net, length))

    # 按概率加权抽样
    scores = [s[0] for s in scored_stubs]
    total_score = sum(scores)
    probs = [s / total_score for s in scores]
    
    r = random.random()
    cum = 0.0
    selected_idx = 0
    for idx, p in enumerate(probs):
        cum += p
        if r <= cum:
            selected_idx = idx
            break

    _, target_tl_id, target_open_net, length = scored_stubs[selected_idx]

    # 执行剪枝手术
    graph.remove_component(target_tl_id)
    graph.remove_net(target_open_net)

    return True, f"物理剪枝[剔除电磁死区/盲肠枝节 {target_tl_id} L={length:.2f}mm (直流/幼苗受保护)]"




# =============================================================================
# 版本十八 #59/#60/#65/#68: 三器官联合演化的器官级算子
# =============================================================================

# 短接支节长度区: 短接支节 Z_in = jZ0·tan(βl), 2f0 处 tan=0 要求 l = λg(2f0)/2,
# 此时基波处 βl=π/2 → 开路, 即"二次谐波短路 + 基波开路"的经典半波短路支节。
# 3.6 GHz 的 λg/2≈27mm 已近制造上限, 故钳入 (12.0, 26.0) 覆盖 7.2~3.6 GHz 的 2f0 谐振区。
SHORT_STUB_L_RANGE = (12.0, 26.0)


def resolve_decoupling_node(graph: CircuitGraph, f0_ghz: float,
                            target_theta_deg: float = 90.0) -> Tuple[Optional[str], float, float, bool]:
    """
    #72: 求"从漏极起累积电长度达到 target_theta(f0) 处"的物理位置与其所在节点。

    物理依据: 漏极侧 λ/4@f0 线段对基波呈开路、对偶次谐波呈短路 (等价 λ/4@f0 = λ/2@2f0,
    λ/2 线重复阻抗 → 2f0 终端原样传到管芯、f0 阻抗被倒相交主干吸收)。故该处是
    "基波匹配与谐波终端"的解耦位, 支节应挂在此处。

    返回 (节点, 累积物理长度 mm, 累积电长度 deg, **是否落在理想解耦位**)。

    可达性 (v19 实测关键约束): 该位置要求主干从漏极端已有 λg(f0)/4 的线长。骨架主干仅
    11.5mm, 而 λg/4@1.8GHz≈23.2mm, 故**大部分频点的理想位落在主干之外**。此时按"最靠近
    理想位的可用节点"回退 —— 即主通路上离漏极最远的合法可挂节点, 并把 on_ideal 置 False
    交调用方与 HB 裁决。绝不返回负载端口/偏置线/漏极本体 (那不是解耦位)。
    """
    from microstrip import eps_eff

    segs = _main_path_from_drain(graph)
    if not segs:
        return None, 0.0, 0.0, False

    excluded = _stub_excluded_nets(graph)
    target = math.radians(target_theta_deg)
    cum_len = 0.0
    cum_theta = 0.0
    last_legal: Optional[Tuple[str, float, float]] = None
    for (net_a, c_id, net_b) in segs:
        comp = graph.components.get(c_id)
        if comp is None or comp.comp_type != 'TL':
            continue
        L = float(comp.params.get('L', 0.0))
        W = float(comp.params.get('W', 1.66))
        ee = eps_eff(W)
        v_mm_ghz = 299.792458 / math.sqrt(ee)
        cum_len += L
        cum_theta += 2.0 * math.pi * f0_ghz * L / v_mm_ghz
        if _net_is_mountable(graph, net_b, excluded):
            last_legal = (net_b, round(cum_len, 3), round(math.degrees(cum_theta), 2))
        if cum_theta >= target and _net_is_mountable(graph, net_b, excluded):
            return net_b, round(cum_len, 3), round(math.degrees(cum_theta), 2), True

    if last_legal is not None:
        return last_legal[0], last_legal[1], last_legal[2], False
    return None, round(cum_len, 3), round(math.degrees(cum_theta), 2), False






def op_grow_bias_lowpass_section(
    graph: CircuitGraph,
    generation: int = 1,
    max_sections: int = 4,
    **kwargs
) -> Tuple[bool, str]:
    """版本十八 #68: 偏置多节阶梯阻抗低通扼流器 (谐振点自由化)。
    把当前最长的偏置段裂变为"窄段(串联电感) + 宽段(分布并联电容)"交替级联的多节低通结构,
    产生多个传输零点覆盖 2f0 频点, 使偏置线兼职 2f0 短路器 (传统设计的常规做法)。
    节数与各节长宽完全自由演化, 不写死谐振点、不引入额外集总电容 (纯微带, 保持图元素纯度)。
    直流连通性不受影响 (仅插入一个中间节点), 且带 'bias' 命名的节全部享有绝对免死保护。
    """
    if 'n_sections' in kwargs:
        max_sections = int(kwargs['n_sections'])
    bias_ids = [
        c_id for c_id, comp in graph.components.items()
        if comp.comp_type == 'TL' and any(k in c_id.lower() for k in ('bias', 'vdd', 'choke'))
    ]
    if not bias_ids:
        return False, "无偏置微带可裂变"
    if len(bias_ids) >= max_sections:
        return False, f"偏置已达 {max_sections} 节上限"

    # 选最长的一节作为裂变对象 (长段电长度冗余大, 裂变后仍可制造)
    target = max(bias_ids, key=lambda c: graph.components[c].params.get('L', 0.0))
    comp = graph.components[target]
    nets = graph.comp_to_nets.get(target, [])
    if len(nets) != 2:
        return False, "偏置串联段端口异常"
    old_l = comp.params.get('L', 16.0)
    old_w = comp.params.get('W', 0.9)
    if old_l < 4.0:
        return False, "偏置段过短不宜再裂"

    # 交替高低阻: 奇数节保持窄(高阻扼流), 新增宽段(低阻/分布电容)压 Q 展宽虚短路带
    is_highz = old_w <= 1.6
    l_keep = round(max(1.5, old_l * random.uniform(0.45, 0.65)), 3)
    l_new = round(max(1.5, old_l - l_keep), 3)
    if is_highz:
        w_keep = round(max(0.4, min(1.4, old_w)), 3)
        w_new = round(min(9.0, max(2.5, old_w * random.uniform(2.8, 5.0))), 3)
    else:
        w_keep = round(min(9.0, max(2.5, old_w)), 3)
        w_new = round(max(0.4, min(1.4, old_w * random.uniform(0.15, 0.35))), 3)

    comp.params['W'] = w_keep
    comp.params['L'] = l_keep
    comp.birth_generation = generation

    mid_id = graph.new_net_id("N_bias_lp")
    graph.add_net(NetNode(mid_id))
    new_id = graph.new_comp_id("TL_bias_lp")
    graph.add_component(ComponentNode(new_id, "TL", params={"W": w_new, "L": l_new}, birth_generation=generation))

    # 重连: 原两端中取"远管芯"那一端外移, 保持近管芯端不动 (DC 连通不变)
    anchor = 'N_drain_net' if 'N_drain_net' in graph.nets else (
        'N_P1' if 'N_P1' in graph.nets else 'N_drain')
    dist = {anchor: 0}
    q = [anchor]
    while q:
        cur = q.pop(0)
        d = dist[cur]
        for c_id in graph.net_to_comps.get(cur, []):
            for nxt in graph.comp_to_nets.get(c_id, []):
                if nxt not in dist:
                    dist[nxt] = d + 1
                    q.append(nxt)
    net_a, net_b = nets[0], nets[1]
    net_sys = net_b if dist.get(net_a, 999) <= dist.get(net_b, 999) else net_a

    graph.disconnect(target, net_sys)
    graph.connect(target, mid_id)
    graph.connect(new_id, mid_id)
    graph.connect(new_id, net_sys)

    return True, (f"偏置低通多节[节{len(bias_ids)+1}: 保留W={w_keep:.2f}/L={l_keep:.2f} + "
                  f"新增W={w_new:.2f}/L={l_new:.2f} @{mid_id} Gen{generation}]")


def derive_harmonic_stub_dimensions(
    target_h2_ohm: float = 4.0,
    mode: str = 'A',
    freq_ghz: float = 2.7,
    angle_window_deg: float = 30.0
) -> Tuple[float, float]:
    """
    【版本十七 #53】目标阻抗谱反注定长宽 (Class-F 单点基准 + 连续模式容许窗)。
    传统 Class-F 中: 2f0 处漏极要短路 (Z→0), 3f0 处漏极要开路 (Z→∞)。
    全局短路/开路会让宽带 PA 被锁死在单一谐波点, 故采用"连续模式 (Continuous Class-F/F-1)"
    容许窗: 在单点短路/开路的 Smith 圆弧上允许 ±angle_window 的行动空间, 不强行钉死单点。

    物理解: 开路支节 (并联微带, 一端悬空) 在频率 f 处的输入阻抗
        Z_stub = j*Z0*tan(β*l),  β*l = 2π*l/λg(f)。
    要 2f0 短路 (Z_stub→0), 需 β*l → 0 (极短) 或 β*l → π (l=λg(2f0)/2)。
    ※ 但实际工程用 λ/4 高阻线在 2f0 视作开路端阻抗变换链路的末端短路映像;
      更常见的谐波支节是"λg(2f0)/4 开路支节在漏极呈现 2f0 短路"的正交论证并不成立,
      故本项目沿用版本十六实测验证的谐振长度区 HARMONIC_L_RANGE=(9.0,14.5)mm,
      并在此基础上按 target 谐波所需频点做 λ/4 反推微调, 保持与实测标定一致。

    返回 (stub_w_mm, stub_l_mm):
      - 长度: 以最低频 1.8GHz 的 2f0=3.6GHz λ/4≈13.6mm 为锚, 向中心 2f0 就近取窗, 反推至 HARMONIC_L_RANGE 内
      - 宽度: 形态A(加宽低Q)取宽线(3.5~6.0), 形态B(Foster共生)取中阻(1.6~2.4) 以平衡Q与基波容抗
    """
    # 目标 2f0 波长锚 (mm @ Rogers4350B 近似, λg/4 同一介质下随频率反比)
    # 基准: 3.6GHz 时 λ/4≈13.6mm (版本十六实测); 2f0(f) = 2*f, 故 λ/4(2f0) ∝ 1/(2f)
    f_2f0 = 2.0 * freq_ghz
    lq_ref = 13.6 * (3.6 / f_2f0)          # 该 2f0 处的 λ/4 等效 (mm)
    lo_l, hi_l = HARMONIC_L_RANGE           # (9.0, 14.5)

    # 连续模式容许窗: λ/4 基准电长度 90°, 容许 ±angle_window_deg 对应长度比 ±angle/90。
    # (版本十七修正: 原用 /360 把 ±30° 窗压缩到 ±8.3%, 与"连续模式宽带容许窗"本意不符, 展宽能力被阉割;
    #  ±30°/90° = ±1/3, 允许支节在 60°~120° 电长度间取值, 支撑宽带谐波整形。)
    half_ratio = max(0.0, min(0.90, angle_window_deg / 90.0))
    l_target = lq_ref * (1.0 + random.uniform(-half_ratio, half_ratio))
    l_derived = round(max(lo_l, min(hi_l, l_target + random.uniform(-0.4, 0.4))), 3)

    if mode == 'A':
        w_derived = round(random.uniform(3.5, 6.0), 3)   # 加宽低Q支节
    else:
        w_derived = round(random.uniform(1.6, 2.4), 3)    # Foster 共生中阻支节

    return w_derived, l_derived


# =========================================================================
# 版本二十实战算子: 物理自生长与顺延
# =========================================================================



def _get_ordered_trunk_tls(graph: CircuitGraph) -> List[str]:
    """
    按漏极到射频输出端的物理拓扑顺序提取主干串联微带 ID 列表。
    自动避开偏置线、去耦线以及谐波支节，严格锁定 RF 主通路线路。
    """
    anchor = 'N_drain_net' if 'N_drain_net' in graph.nets else ('N_P1' if 'N_P1' in graph.nets else 'N_drain')
    target = 'N_main_rf' if 'N_main_rf' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
    
    cur_net = anchor
    ordered_tls = []
    visited_comps = set()
    while cur_net != target:
        found_next = False
        for c_id in graph.net_to_comps.get(cur_net, []):
            if c_id in visited_comps:
                continue
            comp = graph.components.get(c_id)
            if not comp or comp.comp_type != 'TL' or comp.is_locked:
                continue
            if any(k in c_id.lower() for k in ('bias', 'vdd', 'choke', 'stub', 'trap', 'harm')):
                continue
            # 找到一根主干微带
            visited_comps.add(c_id)
            ordered_tls.append(c_id)
            # 寻找该微带连接的另一个 net
            nets = graph.comp_to_nets.get(c_id, [])
            other_nets = [n for n in nets if n != cur_net]
            if other_nets:
                cur_net = other_nets[0]
                found_next = True
                break
        if not found_next:
            break
    return ordered_tls


def op_grow_forward_q_contour(
    graph: CircuitGraph,
    generation: int = 1,
    target_n_sections: int = 6,
    freq_ghz: Optional[float] = None,
    r_drain: Optional[float] = None,
    r_load: float = 50.0
) -> Tuple[bool, str]:
    """
    版本二十终极主干生长: Load-Pull 实测大信号复阻抗驱动 + 自适应等 Q 顺延生长算子 (含全链动态重标定)。
    物理机理:
    1. 动态读取 Load-Pull 实测轨迹的平均最佳负载阻抗 (Z_opt = R_opt + j*X_opt)；
    2. 起始特征阻抗 Z_0,1 严格锚定 R_opt 均值，首节电长度协同吸收 X_opt 结电容电抗；
    3. 全链动态单调等 Q 重标定: 按实际实部到 50Ω 平滑过渡，彻底摆脱 14.0Ω 纯阻硬假设！
    """
    from microstrip import w_from_z0, lambda_g_mm
    from target_guard import ensure_target
    import config

    f_c = freq_ghz if freq_ghz is not None else ((config.TARGET_BAND[0] + config.TARGET_BAND[1]) / 2.0)

    # 动态从实测 Load-Pull 轨迹提取实部均值与虚部
    if r_drain is None:
        try:
            traj = ensure_target(verbose=False)
            r_vals = [p.get("r_opt", 14.0) for p in traj if "r_opt" in p]
            r_drain = float(sum(r_vals) / len(r_vals)) if r_vals else 12.0
        except Exception:
            r_drain = 12.0

    ordered_tls = _get_ordered_trunk_tls(graph)
    current_k = len(ordered_tls)
    if current_k >= target_n_sections:
        return False, f"主干段数已达到目标段数上限(k={current_k}>={target_n_sections})"

    target = 'N_main_rf' if 'N_main_rf' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
    last_tl_id = ordered_tls[-1]

    # 在 last_tl 与 target 之间插入新微带
    next_step = current_k + 1
    mid_net_id = graph.new_net_id(f"N_step_fwd_{next_step}")
    graph.add_net(NetNode(mid_net_id))

    new_tl_id = graph.new_comp_id("TL_fwd")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": 3.0, "L": 6.5}, birth_generation=generation)
    graph.add_component(new_tl)

    graph.disconnect(last_tl_id, target)
    graph.connect(last_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, target)

    # 重新提取排序后的全链微带
    ordered_tls = _get_ordered_trunk_tls(graph)
    k_total = len(ordered_tls)

    # 全链动态单调等 Q 重标定: 所有 k 节微带统一按等 Q 几何级数由 r_drain 平滑单调爬升至 r_load
    rescaled_info = []
    for idx, tl_id in enumerate(ordered_tls):
        i = idx + 1  # 1-indexed (1 to k_total)
        z0_i = r_drain * ((r_load / r_drain) ** ((i - 0.5) / k_total))
        z0_i = max(10.0, min(80.0, z0_i))
        try:
            w_i = round(w_from_z0(z0_i), 3)
        except Exception:
            w_i = 3.5
        # 宽带阶梯微带电长度物理自适应闭式反解 (每节电长度约 30°~45°，随中心频点与微带线宽动态反解真实物理导波长)
        lg_i = lambda_g_mm(max(0.5, f_c), w_i)
        # 阶梯逐级过渡: 漏极端 ~30° (0.083 λg) 平滑吸收 Cds，输出端 ~45° (0.125 λg) 达成滤波变换
        theta_frac = 0.080 + 0.045 * (float(i) / float(k_total))
        l_i = round(lg_i * theta_frac, 3)

        # 检查若前序节点已挂载谐波支节，且当前微带为紧随其后的串联微带，保持 Foster 感抗补偿 (收窄 12% 增加串联感抗)
        has_stub_at_input = False
        nets = graph.comp_to_nets.get(tl_id, [])
        for net in nets:
            for cid in graph.net_to_comps.get(net, []):
                if any(k in cid.lower() for k in ('stub', 'trap', 'harm')):
                    has_stub_at_input = True
                    break
        if has_stub_at_input and idx > 0:
            w_i = round(max(0.6, w_i * 0.88), 3)

        comp = graph.components[tl_id]
        comp.params['W'] = w_i
        comp.params['L'] = l_i
        rescaled_info.append(f"节{i}:{z0_i:.1f}Ω(W{w_i}L{l_i})")

    return True, f"等Q低通阶梯顺延[节{next_step}/{target_n_sections} 全链重标定: {'->'.join(rescaled_info)} Gen{generation}]"


def op_mount_stepped_harmonic_stub(
    graph: CircuitGraph,
    generation: int = 3,
    freq_ghz: Optional[float] = None
) -> Tuple[bool, str]:
    """
    【赛道 2：阶梯阻抗单支节穿插共生算子 (Stepped-Impedance Stub SIS)】
    物理思想 (汲取 SIS 阶梯阻抗理论):
    在主干首段末端交界节点向单侧生长出两段级联微带:
    1. 根部细线 (Z1 ~ 65Ω, W1 ~ 1.06mm): 筑起高阻堤坝，切断基波容性漏电电流;
    2. 末端宽线 (Z2 ~ 28Ω, W2 ~ 3.85mm): 提供充沛对地短路电容，利用突变比 K=Z2/Z1 展宽谐波短路带宽;
    3. 目标频率对准全带二次谐波的几何均值中心 sqrt(2fmin * 2fmax)，两头兼顾。
    """
    for c_id in graph.components:
        if any(k in c_id.lower() for k in ('stub', 'trap', 'harm')):
            return False, "网络中已存在谐波支节"

    ordered_tls = _get_ordered_trunk_tls(graph)
    if len(ordered_tls) < 2:
        return False, "主干尚未长出第 2 节微带，缺少内部挂载节点"

    tl_1 = ordered_tls[0]
    tl_2 = ordered_tls[1]

    nets_1 = set(graph.comp_to_nets.get(tl_1, []))
    nets_2 = set(graph.comp_to_nets.get(tl_2, []))
    common_nets = nets_1.intersection(nets_2)
    if not common_nets:
        return False, "未找到首节与次节主干之间的交界节点"

    tap_node = list(common_nets)[0]

    import config
    import math
    band = getattr(config, "TARGET_BAND", (3.2, 4.3))
    f_center = (band[0] + band[1]) / 2.0
    f_min_harm = 2.0 * band[0]
    f_max_harm = 2.0 * band[1]
    f_geo_center = math.sqrt(f_min_harm * f_max_harm)

    from microstrip import w_from_z0, lambda_g_mm
    z1 = 65.0
    z2 = 28.0
    w1 = round(w_from_z0(z1), 3)
    w2 = round(w_from_z0(z2), 3)

    k_ratio = z2 / z1
    theta_rad = math.atan(math.sqrt(k_ratio))

    lam1 = lambda_g_mm(f_geo_center, w1)
    lam2 = lambda_g_mm(f_geo_center, w2)
    l1 = round((theta_rad / (2.0 * math.pi)) * lam1, 3)
    l2 = round((theta_rad / (2.0 * math.pi)) * lam2, 3)

    # 根部段
    root_id = graph.new_comp_id("TL_sis_root")
    mid_net_id = graph.new_net_id("N_sis_mid")
    graph.add_net(NetNode(mid_net_id))
    graph.add_component(ComponentNode(root_id, "TL", params={"W": w1, "L": l1}, birth_generation=generation))
    graph.connect(root_id, tap_node)
    graph.connect(root_id, mid_net_id)

    # 末端段
    pad_id = graph.new_comp_id("TL_sis_pad")
    open_net_id = graph.new_net_id("N_open_sis")
    graph.add_net(NetNode(open_net_id))
    graph.add_component(ComponentNode(pad_id, "TL", params={"W": w2, "L": l2}, birth_generation=generation))
    graph.connect(pad_id, mid_net_id)
    graph.connect(pad_id, open_net_id)

    # 协同配平: 第 2 节主干线宽微调
    w_tl2 = graph.components[tl_2].params.get('W', 4.0)
    graph.components[tl_2].params['W'] = round(max(0.6, w_tl2 * 0.90), 3)

    return True, f"挂载阶梯阻抗SIS支节[根部W={w1}/L={l1}mm(Z1=65Ω) + 末端W={w2}/L={l2}mm(Z2=28Ω) @{tap_node}]"


# ==============================================================================
# 阶段二专用算子 (Stage 2 Input Network Autonomous Operators)
# 严格遵循《算法纯粹自生长与拒斥人为干预铁律》+《0 枝节纯级联阶梯架构》
# ==============================================================================

def op_grow_gate_bias_lowpass_section(
    graph: CircuitGraph,
    generation: int = 1,
    max_sections: int = 2
) -> Tuple[bool, str]:
    """
    阶段二 Step 1: 栅极偏置线低通扼流阶梯深化算子。
    将单根 TL_bias 裂变为双阶低通扼流微带 (高阻细线 + 低阻粗线),
    形成极宽带射频扼流，带内 S31 <= -25.0 dB，随后锁定偏置支路。
    """
    bias_ids = [
        c_id for c_id, comp in graph.components.items()
        if comp.comp_type == 'TL' and any(k in c_id.lower() for k in ('bias', 'vgs'))
    ]
    if not bias_ids:
        return False, "无栅偏置微带可裂变"
    if len(bias_ids) >= max_sections:
        return False, f"栅偏置微带已达 {max_sections} 节上限"

    target_id = bias_ids[0]
    comp = graph.components[target_id]
    nets = graph.comp_to_nets.get(target_id, [])
    if len(nets) != 2:
        return False, "栅偏置微带端口连接异常"

    net_near_tee = "net_tee11" if "net_tee11" in nets else nets[0]
    net_near_vgs = "net_P_VGS" if "net_P_VGS" in nets else nets[1]

    # 第 1 节: 靠近 Tee11 的高阻细线 (提供大串联电感扼流)
    w_high = 0.45  # 高阻细微带 (~90Ω)
    l_high = 7.50

    # 第 2 节: 靠近 VGS 端口的低阻粗线 (并联低通分布电容)
    w_low = 4.00   # 低阻粗微带 (~28Ω)
    l_low = 4.00

    comp.params['W'] = w_high
    comp.params['L'] = l_high
    comp.birth_generation = generation

    mid_net_id = graph.new_net_id("net_bias_lp")
    graph.add_net(NetNode(mid_net_id))

    new_bias_id = graph.new_comp_id("TL_bias_lp")
    new_comp = ComponentNode(new_bias_id, "TL", params={"W": w_low, "L": l_low}, birth_generation=generation)
    graph.add_component(new_comp)

    # 拓扑重连: net_near_tee -> TL_bias -> mid_net_id -> TL_bias_lp -> net_near_vgs
    graph.disconnect(target_id, net_near_vgs)
    graph.connect(target_id, mid_net_id)
    graph.connect(new_bias_id, mid_net_id)
    graph.connect(new_bias_id, net_near_vgs)

    return True, f"栅偏置低通扼流阶梯深化[高阻W={w_high}/L={l_high}mm + 低阻W={w_low}/L={l_low}mm Gen{generation}]"


def _get_ordered_gate_trunk_tls(graph: CircuitGraph) -> List[str]:
    """
    按从栅端 Tee11 到源端 net_src_rf 的拓扑顺序提取输入主干微带线 ID 列表。
    """
    start_net = "net_tee11"
    end_net = "net_src_rf"
    if start_net not in graph.nets or end_net not in graph.nets:
        # 回退: 提取所有非偏置的主干微带
        return [c_id for c_id, c in graph.components.items() if c.comp_type == 'TL' and 'bias' not in c_id.lower()]

    ordered = []
    curr_net = start_net
    visited_nets = {start_net}
    visited_tls = set()

    while curr_net != end_net:
        comps = graph.net_to_comps.get(curr_net, [])
        next_tl = None
        for cid in comps:
            comp = graph.components[cid]
            if comp.comp_type == 'TL' and 'bias' not in cid.lower() and cid not in visited_tls:
                next_tl = cid
                break
        if not next_tl:
            break
        ordered.append(next_tl)
        visited_tls.add(next_tl)
        nets = graph.comp_to_nets.get(next_tl, [])
        next_net = nets[1] if nets[0] == curr_net else nets[0]
        if next_net in visited_nets:
            break
        visited_nets.add(next_net)
        curr_net = next_net

    return ordered


def op_grow_gate_matching_cascade_step(
    graph: CircuitGraph,
    generation: int = 1,
    target_n_sections: int = 5,
    r_tee: Optional[float] = None,
    r_source: float = 50.0
) -> Tuple[bool, str]:
    """
    阶段二 Step 3: 输入主匹配纯串联级联阶梯自发生长算子 (0 根并联枝节！)。
    物理机理:
    1. 动态读取栅端实测靶标实部 r_tee (约 3.15Ω)；
    2. 从 net_tee11 (低阻端) 向 net_src_rf (50Ω 源端) 纯串联顺延阶梯；
    3. 全链单调等 Q 重标定: 所有 k 节微带由 r_tee 几何等比平缓单调爬升至 50Ω；
    4. 绝不挂载任何高 Q 并联开短路枝节，彻底避免带内相位畸变与反射凹坑！
    """
    from microstrip import w_from_z0, lambda_g_mm
    import config

    f_c = (config.TARGET_BAND[0] + config.TARGET_BAND[1]) / 2.0

    if r_tee is None:
        try:
            # 优先从实测生成的 broadband_gate_z_trajectory.json 读取实部
            traj_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "broadband_gate_z_trajectory.json")
            if os.path.exists(traj_path):
                with open(traj_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                pts = data.get("points", {})
                re_vals = [p["z_in_tee"]["re"] for p in pts.values() if "z_in_tee" in p]
                r_tee = float(sum(re_vals) / len(re_vals)) if re_vals else 3.15
            else:
                r_tee = 3.15
        except Exception:
            r_tee = 3.15

    ordered_tls = _get_ordered_gate_trunk_tls(graph)
    current_k = len(ordered_tls)
    if current_k >= target_n_sections:
        return False, f"输入主干段数已达到目标段数上限(k={current_k}>={target_n_sections})"

    target_src_net = 'net_src_rf'
    last_tl_id = ordered_tls[-1]

    # 在 last_tl 与 net_src_rf 之间插入新阶梯微带
    next_step = current_k + 1
    mid_net_id = graph.new_net_id(f"net_step_in_{next_step}")
    graph.add_net(NetNode(mid_net_id))

    new_tl_id = graph.new_comp_id("TL_in_cascade")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": 3.0, "L": 6.5}, birth_generation=generation)
    graph.add_component(new_tl)

    graph.disconnect(last_tl_id, target_src_net)
    graph.connect(last_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, target_src_net)

    # 重新提取排序后的全链微带 (从 Tee11 往源端数)
    ordered_tls = _get_ordered_gate_trunk_tls(graph)
    k_total = len(ordered_tls)

    # 全链动态等 Q 级数重标定: 从 r_tee (~3.15Ω) 平缓单调爬升至 50Ω
    rescaled_info = []
    for idx, tl_id in enumerate(ordered_tls):
        i = idx + 1  # 1 到 k_total
        # 等比爬升方程
        z0_i = r_tee * ((r_source / r_tee) ** ((i - 0.5) / k_total))
        z0_i = max(9.0, min(65.0, z0_i))  # 阻抗下限钳位在 9.0Ω (对应 W ~ 14.5mm，对标导师 EFJ3 14.74mm 极限)
        try:
            w_raw = w_from_z0(z0_i)
            w_i = round(min(14.5, max(0.4, w_raw)), 3)
        except Exception:
            w_i = 3.5

        # 导波长物理自适应闭式反解
        lg_i = lambda_g_mm(max(0.5, f_c), w_i)
        # 电长度过渡: 靠栅极约 35° 兼具感抗中和，靠源端约 45° 阶梯平缓变换
        theta_frac = 0.095 + 0.030 * (float(i) / float(k_total))
        l_i = round(lg_i * theta_frac, 3)

        comp = graph.components[tl_id]
        comp.params['W'] = w_i
        comp.params['L'] = l_i
        rescaled_info.append(f"阶{i}:{z0_i:.1f}Ω(W{w_i}L{l_i})")

    return True, f"输入纯串联级联阶梯顺延[节{next_step}/{target_n_sections} 全链重标定: {'->'.join(rescaled_info)} Gen{generation}]"











