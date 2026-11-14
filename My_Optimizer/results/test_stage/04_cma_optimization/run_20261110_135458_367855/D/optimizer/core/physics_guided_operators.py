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
import sys
from typing import Dict, List, Optional, Tuple

from circuit_graph import CircuitGraph, ComponentNode, NetNode, initial_output_bias_params
from network_contract import prepare_junction_geometry, place_stub_on_uniform_trunk

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

import os

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(CORE_DIR)
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
for _p in (CORE_DIR, MY_OPT_DIR, PROJECT_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)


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
        f_scan_start = getattr(config, 'F_START', round(target_band[0] - 0.4, 2))
        f_scan_stop = getattr(config, 'F_STOP', round(target_band[1] + 0.5, 2))
    except Exception:
        f_scan_start = round(target_band[0] - 0.4, 2)
        f_scan_stop = round(target_band[1] + 0.5, 2)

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


def op_seed_output_bias_ladder(
    graph: CircuitGraph,
    generation: int = 0,
    freq_ghz: Optional[float] = None,
) -> Tuple[bool, str]:
    """Atomically construct the existing two-section output-bias ladder."""
    if any(c.comp_type == "TL" and any(k in cid.lower() for k in ("bias", "vdd", "choke"))
           for cid, c in graph.components.items()):
        return False, "启动偏置已存在；阶梯偏置只允许一次完整构建"
    required = {"P_Drain", "P_VDD", "TL_main", "C_Bypass"}
    if not required.issubset(graph.components) or not {"N_main_rf", "N_vdd_in"}.issubset(graph.nets):
        return False, "单主干种子缺少输出偏置接口"

    import config
    from microstrip import lambda_g_mm
    band = getattr(config, "TARGET_BAND", (3.2, 4.3))
    f_center = float(freq_ghz) if freq_ghz is not None else math.sqrt(float(band[0]) * float(band[1]))
    w_high = float(getattr(config, "TL_BIAS_HIGH_Z_MIN_WIDTH_MM", 0.80))
    w_low = 3.85
    l_high = round(lambda_g_mm(f_center, w_high) * 0.222, 2)
    l_low = round(lambda_g_mm(f_center, w_low) * 0.042, 2)
    mid = graph.new_net_id("N_bias_lp")
    graph.add_net(NetNode(mid))
    graph.add_component(ComponentNode("TL_bias", "TL", params={"W": w_high, "L": l_high},
                                      birth_generation=generation))
    low_id = graph.new_comp_id("TL_bias_lp")
    graph.add_component(ComponentNode(low_id, "TL", params={"W": w_low, "L": l_low},
                                      birth_generation=generation))
    graph.connect("TL_bias", "N_main_rf")
    graph.connect("TL_bias", mid)
    graph.connect(low_id, mid)
    graph.connect(low_id, "N_vdd_in")
    # Preserve the established supply-terminal ordering used by ADS export.
    graph.net_to_comps["N_vdd_in"] = [low_id] + [
        cid for cid in graph.net_to_comps["N_vdd_in"] if cid != low_id]
    prepare_junction_geometry(graph)
    return True, (f"输出阶梯偏置一次构建[高阻W={w_high:.2f}/L={l_high:.2f} mm + "
                  f"低阻W={w_low:.2f}/L={l_low:.2f} mm]")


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
            if any(k in c_id.lower() for k in ('bias', 'vdd', 'choke', 'stub', 'trap', 'harm', 'sis')):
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
    r_load: float = 50.0,
    *, run_prefix: Optional[str] = None, local_max_evals: Optional[int] = None, growth_report=None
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

    f_c = freq_ghz if freq_ghz is not None else math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))

    # 动态从实测 Load-Pull 轨迹提取实部均值与虚部
    if r_drain is None:
        try:
            traj = ensure_target(verbose=False)
            r_vals = [p["r_opt"] for p in traj]
            r_drain = float(sum(r_vals) / len(r_vals))
        except Exception as exc:
            raise RuntimeError("无有效负载目标，禁止固定阻抗兜底") from exc

    ordered_tls = _get_ordered_trunk_tls(graph)
    current_k = sum(not graph.components[c].params.get('junction_neck') for c in ordered_tls)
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

    attached = [cid for cid in graph.net_to_comps[target] if cid != last_tl_id
                and graph.components[cid].comp_type == 'TL'
                and any(k in cid.lower() for k in ('bias','sis_root','stub','trap'))]
    for cid in attached:
        graph.disconnect(cid,target)
        graph.connect(cid,mid_net_id)
    graph.disconnect(last_tl_id, target)
    graph.connect(last_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, target)

    # 重新提取排序后的全链微带
    ordered_tls = _get_ordered_trunk_tls(graph)
    k_total = sum(not graph.components[c].params.get('junction_neck') for c in ordered_tls)

    # 物理分段与解耦锁定机制 (Decoupling Invariant Protection):
    # 若网络中已存在公式初值节点 N_decouple_stub_mount，
    # 位于解耦节点之前的微带属于公式初值前置主干 (初始总长由补偿响应估计，保护低频中频虚部与谐波反演开路)，
    # 先对后级微带给出级联初值，再由完整网络反馈释放相关 W/L！
    decouple_net = "N_decouple_stub_mount"
    pre_tls = []
    post_tls = []
    found_decouple = False

    if decouple_net in graph.nets:
        # 遍历主干微带，以 decouple_net 为界划分前置与后置
        for tl_id in ordered_tls:
            nets = graph.comp_to_nets.get(tl_id, [])
            if not found_decouple:
                pre_tls.append(tl_id)
                if decouple_net in nets:
                    found_decouple = True
            else:
                post_tls.append(tl_id)
    else:
        # 严格遵守固定前置段契约 (Fixed Pre-Stage Invariant): 首节 TL_main 永远锁定为前置定桩段！
        pre_tls = [ordered_tls[0]]
        post_tls = list(ordered_tls[1:])

    rescaled_info = []

    # 1. 前置解耦主干: 锁定物理尺寸，不被后级顺延抹平
    for tl_id in pre_tls:
        c = graph.components[tl_id]
        rescaled_info.append(f"锁定前置[{tl_id}:W{c.params.get('W', 4.0)}L{c.params.get('L', 5.0)}mm]")

    # 2. 后级顺延主干: 基于完整网络多频响应与传输线关系的离散尺寸数值搜索 (版本34主干引擎)
    post_tls = [c for c in post_tls if not graph.components[c].params.get('junction_neck')]
    if post_tls:
        if local_max_evals is not None:
            from trunk_predictor import extract_trunk_2port_s_parameters, search_optimal_trunk_dimensions
            from srft_synthesizer import refine_complete_network
            prior = graph.components[last_tl_id]
            w_prior = float(prior.params['W'])
            l_prior = float(prior.params['L'])
            # 临时克隆网络提取末端接入新主干前的两端口 S 参数 (包含所有偏置、主干与已有支路)
            temp_graph = graph.clone()
            temp_graph.remove_component(new_tl_id)
            temp_graph.disconnect(last_tl_id, mid_net_id)
            temp_graph.connect(last_tl_id, target)
            for c in attached:
                temp_graph.disconnect(c, mid_net_id)
                temp_graph.connect(c, target)
            temp_graph.remove_net(mid_net_id)
            try:
                s_params, p_elapsed = extract_trunk_2port_s_parameters(temp_graph, 'out', None, run_prefix=run_prefix or 'trunk_probe')
                pad=next((c for c in temp_graph.components.values() if c.params.get('interface_role')=='out_rf_interface'),None)
                pad_dims=(pad.params['W'],pad.params['L']) if pad else None
                search_res = search_optimal_trunk_dimensions(s_params, ensure_target(), w_prior, l_prior,
                    c_block_pf=config.C_BLOCK_PF,rf_interface=pad_dims)
                new_tl.params['W'] = search_res['best_w']
                new_tl.params['L'] = search_res['best_l']
                pred_dist = search_res['predicted_max_distance']
                if growth_report is not None: growth_report.update(component_id=new_tl_id, seed=search_res)
                search_info = f"数值搜索({search_res['numeric_search_count']}次,耗时{search_res['search_elapsed_sec']:.2f}s,预测最差距离={pred_dist:.4f})"
            except Exception as e:
                new_tl.params['W'] = w_prior
                new_tl.params['L'] = 0.1 * lambda_g_mm(f_c, w_prior)
                pred_dist = float('nan')
                search_info = f"搜索异常降级({e})"
            prepare_junction_geometry(graph)
            error = refine_complete_network(graph, 'out', ensure_target(),
                component_ids=[last_tl_id, new_tl_id], max_evals=local_max_evals, run_prefix=run_prefix)
            return math.isfinite(error), f'输出主干尺寸(W={new_tl.params["W"]},L={new_tl.params["L"]}|{search_info}) 完整网络局部校正 Gamma={error:.3f}'
        # 旧级联模型只表示一个固定端面的支路；任意位置支路必须由完整图求解。
        if any('sis_root' in c.lower() or 'stub' in c.lower() or 'trap' in c.lower()
               for c in graph.components):
            from srft_synthesizer import refine_complete_network
            prior = graph.components[last_tl_id]
            new_tl.params['W'] = float(prior.params['W'])
            new_tl.params['L'] = 0.1 * lambda_g_mm(f_c, new_tl.params['W'])
            prepare_junction_geometry(graph)
            ids = [last_tl_id, new_tl_id] if local_max_evals else post_tls
            error = refine_complete_network(graph, 'out', ensure_target(), component_ids=ids,
                                            run_prefix=run_prefix, max_evals=local_max_evals)
            if not math.isfinite(error):
                return False, '多支路完整网络校正失败'
            return True, f'输出主干顺延：完整网络校正 Gamma={error:.3f} Gen{generation}'
        from srft_synthesizer import synthesize_srft_output_cascade
        from microstrip import z0_from_w
        
        # 提取前置微带尺寸 (严格提取 pre_tls 末端或首端)
        c_pre = graph.components[pre_tls[-1]]
        w_pre = float(c_pre.params.get('W', 4.02))
        l_pre = float(c_pre.params.get('L', 3.00))

        # 提取谐波陷阱支节尺寸
        stub_sections = None
        root = next((c for c in graph.components if 'sis_root' in c.lower()),None)
        pad = next((c for c in graph.components if 'sis_pad' in c.lower()),None)
        if root and pad:
            c1 = graph.components[root]
            c2 = graph.components[pad]
            stub_sections = [
                (float(c1.params.get('W', config.TL_MIN_WIDTH_MM)), float(c1.params.get('L', 6.0))),
                (float(c2.params.get('W', 3.20)), float(c2.params.get('L', 5.0))),
            ]

        # 提取实测 Load-Pull 最佳复阻抗字典 (严格参数化驱动，彻底禁用硬编码兜底)
        zopt_dict = {}
        try:
            traj = ensure_target(verbose=False)
            for p in traj:
                if "freq_ghz" in p and "r_opt" in p and "x_opt" in p:
                    zopt_dict[float(p["freq_ghz"])] = complex(float(p["r_opt"]), float(p["x_opt"]))
        except Exception as e:
            raise RuntimeError(f"[SRFT Output Synthesis] 提取 Load-Pull 目标轨迹失败: {e}。已彻底禁用硬编码兜底！") from e

        if not zopt_dict:
            raise RuntimeError("[SRFT Output Synthesis] 提取的 Load-Pull 最佳复阻抗字典为空！已彻底禁用硬编码兜底！")

        k_post = len(post_tls)
        c_block = float(getattr(config, 'C_BLOCK_PF', 15.0))
        best_w, best_l, best_g, dt = synthesize_srft_output_cascade(
            freq_pts=zopt_dict,
            w_pre=w_pre,
            l_pre=l_pre,
            stub_sections=stub_sections,
            n_sections=k_post,
            max_step_ratio=1.60,
            z_load=r_load,
            c_block_pf=c_block
        )

        for idx, tl_id in enumerate(post_tls):
            w_i = best_w[idx]
            l_i = best_l[idx]
            z0_i = z0_from_w(w_i)
            comp = graph.components[tl_id]
            comp.params['W'] = w_i
            comp.params['L'] = l_i
            rescaled_info.append(f"后级节{idx+1}:{z0_i:.1f}Ω(W{w_i:.2f}L{l_i:.2f})")

        prepare_junction_geometry(graph)
        from srft_synthesizer import refine_complete_network
        ids = [last_tl_id, new_tl_id] if local_max_evals else post_tls
        best_g=refine_complete_network(graph,'out',ensure_target(),component_ids=ids,
                                       run_prefix=run_prefix,max_evals=local_max_evals)
        return True, f"输出SRFT阶梯顺延[节{next_step}/{target_n_sections} 最优Gamma={best_g:.3f}: {'->'.join(rescaled_info)} Gen{generation}]"

    prepare_junction_geometry(graph)
    return True, f"输出主干顺延完成[节{next_step}/{target_n_sections} Gen{generation}]"


def harmonic_seed_reactance(f_center_ghz):
    """配置的近似 C/L 仅生成位置初值，不提取内部寄生或宣称谐波最优。

    X_seed=1/(omega*C)-omega*L 沿用已有近似补偿式；带封装模型仍完整
    留在 ADS 中，不额外并接这些元件。实际位置和支路尺寸由全网 HB 微调。
    """
    import config
    c_ds = float(config.STUB_INITIAL_CDS_PF)*1e-12
    l_bond = float(config.STUB_INITIAL_LBOND_NH)*1e-9
    if not all(math.isfinite(v) for v in (f_center_ghz,c_ds,l_bond)) or f_center_ghz <= 0 or c_ds <= 0 or l_bond < 0:
        raise ValueError('支路位置近似初值需要正频率/电容及非负电感')
    omega = 2*math.pi*2*f_center_ghz*1e9
    return 1/(omega*c_ds)-omega*l_bond


def op_grow_decoupled_forward_q_contour(
    graph: CircuitGraph,
    generation: int = 2,
    freq_ghz: Optional[float] = None,
    r_drain: Optional[float] = None,
    r_load: float = 50.0
) -> Tuple[bool, str]:
    """
    从单匹配主干展开前置偏移段和后级桥接段。
    C/L 近似补偿及 X=Z0*tan(theta) 给出二次谐波位置初值，非实测最优
    终端；根部搭接/接头模型投影后，由完整多频网络及末端 HB 调整 W/L。
    """
    from microstrip import w_from_z0, lambda_g_mm
    from target_guard import ensure_target
    import config

    f_c = freq_ghz if freq_ghz is not None else math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))

    # 动态从实测 Load-Pull 轨迹提取实部均值
    if r_drain is None:
        try:
            traj = ensure_target(verbose=False)
            r_vals = [p["r_opt"] for p in traj]
            r_drain = float(sum(r_vals) / len(r_vals))
        except Exception as exc:
            raise RuntimeError("无法读取有效负载目标，禁止固定阻抗兜底") from exc

    # 1. 寻找当前主干线路上的初始主干微带
    ordered_tls = _get_ordered_trunk_tls(graph)
    if not ordered_tls:
        return False, "网络中未找到主干微带"

    target_rf_net = 'N_main_rf' if 'N_main_rf' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
    drain_net = 'N_drain_net' if 'N_drain_net' in graph.nets else ('N_P1' if 'N_P1' in graph.nets else 'N_drain')

    # 2. 以目标负载电阻作为前置段阻抗初值，后续完整多频网络优化 W/L。
    z0_pre = r_drain
    z_decouple = math.sqrt(r_drain * r_load)                       # 约 26.5Ω

    try:
        w_pre = round(w_from_z0(z0_pre), 3)
    except Exception as exc:
        raise ValueError("目标阻抗无法换算可实现线宽") from exc

    # 3. 近似寄生补偿式给出二次谐波偏移初值；不是实测谐波目标。
    x_seed_2f = harmonic_seed_reactance(f_c)
    f_2f = 2.0 * f_c
    theta_2f_rad = math.atan(x_seed_2f / z0_pre) % math.pi
    theta_2f_deg = math.degrees(theta_2f_rad)
    lg_2f = lambda_g_mm(f_2f, w_pre)
    l_offset = round((theta_2f_rad / (2.0 * math.pi)) * lg_2f, 3)
    l_offset = max(config.TL_DIMENSION_RESOLUTION_MM, l_offset)

    # 4. 正统单微带前置端面定位 (彻底消除人为 2 节与五五平分技术债)
    old_first_tl = next(c for c in ordered_tls if not graph.components[c].params.get('junction_neck'))
    first_index = ordered_tls.index(old_first_tl)
    previous = ordered_tls[first_index-1] if first_index else None
    near_length = sum(float(graph.components[c].params['L']) for c in ordered_tls[:first_index])
    near_net = (next(n for n in graph.comp_to_nets[old_first_tl] if n in graph.comp_to_nets[previous])
                if previous else drain_net)
    graph.disconnect(old_first_tl, target_rf_net)

    decouple_net = "N_decouple_stub_mount"
    if decouple_net not in graph.nets:
        graph.add_net(NetNode(decouple_net))

    # 单微带 TL_main: 直接由管芯漏极连接至谐波解耦端面
    tl_main = graph.components[old_first_tl]
    tl_main.params['W'] = w_pre
    tl_main.params['L'] = max(config.TL_DIMENSION_RESOLUTION_MM, l_offset-near_length)
    tl_main.birth_generation = generation
    for cn in list(graph.comp_to_nets.get(old_first_tl, [])):
        if cn != near_net:
            graph.disconnect(old_first_tl, cn)
    graph.connect(old_first_tl, decouple_net)

    # 端面节点连接桥接微带向 50Ω 闭合 (供 Step 4 后级自由 SRFT 阶梯顺延)
    if target_rf_net not in graph.net_to_comps.get(decouple_net, []):
        bridge_id = graph.new_comp_id("TL_trunk_bridge")
        w_bridge = round(w_from_z0(z_decouple), 3)
        lg_bridge = lambda_g_mm(f_c, w_bridge)
        l_bridge = round(lg_bridge * 0.10, 3)
        comp_bridge = ComponentNode(bridge_id, "TL", params={"W": w_bridge, "L": l_bridge}, birth_generation=generation)
        graph.add_component(comp_bridge)
        graph.connect(bridge_id, decouple_net)
        graph.connect(bridge_id, target_rf_net)

    prepare_junction_geometry(graph)
    return True, (f"二次谐波单微带主干自生长[L_offset={l_offset}mm(θ2f={theta_2f_deg:.1f}°,Xseed={x_seed_2f:.1f}Ω): "
                  f"W={w_pre}mm @{decouple_net} Gen{generation}]")



def op_mount_stepped_harmonic_stub(
    graph: CircuitGraph,
    generation: int = 3,
    freq_ghz: Optional[float] = None,
    *, run_prefix: Optional[str] = None
) -> Tuple[bool, str]:
    """
    【全频段自适应阶梯阻抗 SIS 谐波支节挂载算子 (废除硬编码 + 端面自然生长)】
    物理思想:
    1. 挂接节点锁定前置阶梯末端解耦截面 N_decouple_stub_mount；
    2. 全频段自适应 SIR 尺寸反解:
       - 低阻宽线 W2/Z2: 由二次谐波高阶模 TE10 截止极限自适应计算，防止色散辐射；
       - 高阻细线 W1/Z1: 由板厂最小线宽极限与微波欧姆损耗自适应计算；
       - 阻抗比 K = Z2 / Z1 闭式反解谐振电长度 theta_res = arctan(sqrt(K))；
       - 动态反解二次谐波几何中心频点下的物理长度 L1 与 L2；
    3. 根据根部全宽选择等宽承载位置，并由实际完整网络反馈调整尺寸。
    """
    for c_id in graph.components:
        if any(k in c_id.lower() for k in ('stub', 'trap', 'harm', 'sis_root', 'sis_pad')):
            return False, "网络中已存在谐波支节"

    # 挂接在公式初值节点 N_decouple_stub_mount
    tap_node = None
    if "N_decouple_stub_mount" in graph.nets:
        tap_node = "N_decouple_stub_mount"
    else:
        ordered_tls = _get_ordered_trunk_tls(graph)
        if len(ordered_tls) >= 2:
            tl_1, tl_2 = ordered_tls[0], ordered_tls[1]
            c_nets = set(graph.comp_to_nets.get(tl_1, [])).intersection(set(graph.comp_to_nets.get(tl_2, [])))
            if c_nets:
                tap_node = list(c_nets)[0]

    if not tap_node:
        return False, "未找到支节挂载节点"

    import config
    band = getattr(config, "TARGET_BAND", (1.8, 3.6))
    f_center = freq_ghz if freq_ghz is not None else math.sqrt(float(band[0]) * float(band[1]))
    f_min_harm = 2.0 * float(band[0])
    f_max_harm = 2.0 * float(band[1])
    f_geo_center = math.sqrt(f_min_harm * f_max_harm)

    from microstrip import w_from_z0, z0_from_w, lambda_g_mm

    # 1. 低阻宽微带: 由二次谐波横向高阶模 TE10 截止安全极限动态定界
    w_te10_limit = (299.792458 / (4.0 * f_max_harm * math.sqrt(config.SUB_ER))) * 0.82
    w2 = round(max(2.0, min(w_te10_limit, 4.5)), 3)
    z2 = round(z0_from_w(w2), 2)

    # 2. 高阻细微带: 由工艺加工极限与趋肤损耗可靠性动态定界
    w_min_process = config.TL_MIN_WIDTH_MM
    w1 = round(max(w_min_process, config.TL_MIN_WIDTH_MM), 3)
    z1 = round(z0_from_w(w1), 2)

    # 3. 自适应阻抗比与谐振电长度
    k_ratio = z2 / z1
    theta_rad = math.atan(math.sqrt(k_ratio))

    # 4. 反解物理长度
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

    place_stub_on_uniform_trunk(graph)
    prepare_junction_geometry(graph)
    from srft_synthesizer import refine_complete_network
    from target_guard import ensure_target
    residual=refine_complete_network(graph,'out',ensure_target(),run_prefix=run_prefix)
    prepare_junction_geometry(graph)
    return True, f"阶梯支路公式初值、完整搭接及全网局部综合: residual={residual:.4f}"


# ==============================================================================
# 阶段二专用算子 (Stage 2 Input Network Autonomous Operators)
# 严格遵循《算法纯粹自生长与拒斥人为干预铁律》+《0 枝节纯级联阶梯架构》
# ==============================================================================

def op_seed_gate_bias_ladder(
    graph: CircuitGraph,
    generation: int = 0,
) -> Tuple[bool, str]:
    """Atomically construct the existing two-section gate-bias low-pass ladder."""
    if any(c.comp_type == "TL" and any(k in cid.lower() for k in ("bias", "vgs"))
           for cid, c in graph.components.items()):
        return False, "启动偏置已存在；阶梯偏置只允许一次完整构建"
    if not {"TL_main", "P_VGS"}.issubset(graph.components) or not {"net_tee11", "net_P_VGS"}.issubset(graph.nets):
        return False, "单主干种子缺少栅极偏置接口"

    import config
    from microstrip import lambda_g_mm
    band = getattr(config, "TARGET_BAND", (3.2, 4.3))
    f_c = math.sqrt(float(band[0]) * float(band[1]))
    w_high = float(getattr(config, "TL_BIAS_HIGH_Z_MIN_WIDTH_MM", 0.80))
    w_low = 3.85
    l_high = round(lambda_g_mm(f_c, w_high) * 0.222, 2)
    l_low = round(lambda_g_mm(f_c, w_low) * 0.042, 2)
    mid = graph.new_net_id("net_bias_lp")
    graph.add_net(NetNode(mid))
    low_id = graph.new_comp_id("TL_bias_lp")
    graph.add_component(ComponentNode("TL_bias", "TL", {"W": w_high, "L": l_high},
                                      birth_generation=generation))
    graph.add_component(ComponentNode(low_id, "TL", {"W": w_low, "L": l_low},
                                      birth_generation=generation))
    graph.connect("TL_bias", "net_tee11")
    graph.connect("TL_bias", mid)
    graph.connect(low_id, mid)
    graph.connect(low_id, "net_P_VGS")
    graph.net_to_comps["net_P_VGS"] = [low_id] + [
        cid for cid in graph.net_to_comps["net_P_VGS"] if cid != low_id]

    prepare_junction_geometry(graph)
    return True, (f"输入阶梯偏置一次构建[高阻W={w_high:.2f}/L={l_high:.2f} mm + "
                  f"低阻W={w_low:.2f}/L={l_low:.2f} mm]")


def _get_ordered_gate_trunk_tls(graph: CircuitGraph) -> List[str]:
    """从 Gate 向源端遍历微带，并越过稳定 RC；不包含固定接口。"""
    from collections import deque
    from network_contract import port_net
    start=port_net(graph,'gate')
    end='net_src_rf' if graph.net_to_comps.get('net_src_rf') else 'net_tee11'
    queue=deque([(start,[])]); seen={start}
    while queue:
        node,ordered=queue.popleft()
        if node==end: return ordered
        for cid in graph.net_to_comps.get(node,[]):
            comp=graph.components[cid]; ns=graph.comp_to_nets[cid]
            if len(ns)!=2: continue
            if comp.comp_type=='TL':
                if comp.is_locked or comp.params.get('interface_role') or any(k in cid.lower() for k in ('bias','vgs','stub','trap','harm','sis')):
                    continue
                next_ordered=ordered+[cid]
            elif comp.comp_type=='R' and 'stab' in cid.lower():
                next_ordered=ordered
            else: continue
            other=ns[1] if ns[0]==node else ns[0]
            if other not in seen:
                seen.add(other);queue.append((other,next_ordered))
    raise ValueError('输入主干未通过稳定 RC 连接至射频侧')


def op_grow_gate_matching_cascade_step(graph,generation=1,target_n_sections=5,r_tee=None,r_source=50.0,*,correction_report=None,run_prefix=None,local_max_evals=None,growth_report=None):
    from gate_target_guard import extract_gate_z_trajectory
    from srft_synthesizer import synthesize_srft_gate_cascade,refine_complete_network
    from microstrip import w_from_z0,lambda_g_mm
    import config
    target=extract_gate_z_trajectory(verbose=False)
    from network_contract import source_targets_at_gate
    target=dict(target,trajectory=source_targets_at_gate(target['trajectory']))
    ordered=_get_ordered_gate_trunk_tls(graph)
    if sum(not graph.components[c].params.get('junction_neck') for c in ordered)>=target_n_sections:
        return False,'达到本候选匹配节数'
    if not graph.net_to_comps.get('net_src_rf'):
        # 首根器件侧主干与后续主干之间隔着并联稳定 RC；第二段接在 RC 的射频侧。
        block='C_Block_In'; tee='net_tee11'; end='net_src_rf'
        if block not in graph.components or tee not in graph.comp_to_nets[block] or graph.net_to_comps[end]:
            return False,'第二根主干的隔直电容/RC边界不符合预期'
        graph.disconnect(block,tee);graph.connect(block,end)
        cid=graph.new_comp_id('TL_in_cascade')
        first=graph.components['TL_main']
        graph.add_component(ComponentNode(cid,'TL',{'W':float(first.params['W']),'L':float(first.params['L'])},birth_generation=generation))
        graph.connect(cid,tee);graph.connect(cid,end)
        prepare_junction_geometry(graph)
        if local_max_evals is not None:
            from trunk_predictor import extract_trunk_2port_s_parameters,search_optimal_trunk_dimensions
            probe=graph.clone();probe.remove_component(cid)
            probe.disconnect(block,end);probe.connect(block,tee)
            s_params,_=extract_trunk_2port_s_parameters(probe,'in',None,
                run_prefix=run_prefix or 'gate_second_probe',end_node=tee)
            pad=next((c for c in probe.components.values() if c.params.get('interface_role')=='in_rf_interface'),None)
            pad_dims=(pad.params['W'],pad.params['L']) if pad else None
            seed=search_optimal_trunk_dimensions(s_params,target['trajectory'],first.params['W'],first.params['L'],
                c_block_pf=config.IN_C_BLOCK_PF,rf_interface=pad_dims)
            graph.components[cid].params.update(W=seed['best_w'],L=seed['best_l'])
            if growth_report is not None: growth_report.update(component_id=cid, seed=seed)
            residual=refine_complete_network(graph,'in',target['trajectory'],component_ids=['TL_main',cid],
                max_evals=local_max_evals,report=correction_report,run_prefix=run_prefix)
            return math.isfinite(residual),f'输入第二根主干探针试算{seed["numeric_search_count"]}组，完整网络校正距离={residual:.4f}'
        return True,'输入第二根主干接入 RC 与隔直电容之间'
    last=ordered[-1];end='net_src_rf';mid=graph.new_net_id('gate_step')
    graph.add_net(NetNode(mid));cid=graph.new_comp_id('TL_in_cascade')
    f=math.sqrt(config.TARGET_BAND[0]*config.TARGET_BAND[1])
    width=w_from_z0(math.sqrt(r_source*sum(p['r_opt'] for p in target['trajectory'])/len(target['trajectory'])))
    graph.add_component(ComponentNode(cid,'TL',{'W':width,'L':lambda_g_mm(f,width)*0.1},birth_generation=generation))
    attached=[c for c in graph.net_to_comps[end] if c != last and graph.components[c].comp_type=='TL'
              and any(k in c.lower() for k in ('sis_root','stub','trap'))]
    for c in attached:
        graph.disconnect(c,end);graph.connect(c,mid)
    graph.disconnect(last,end);graph.connect(last,mid);graph.connect(cid,mid);graph.connect(cid,end)
    ordered=[c for c in _get_ordered_gate_trunk_tls(graph) if not graph.components[c].params.get('junction_neck')]
    if local_max_evals is not None:
        from trunk_predictor import extract_trunk_2port_s_parameters, search_optimal_trunk_dimensions
        prior = graph.components[last]
        w_prior = float(prior.params['W'])
        l_prior = float(prior.params['L'])
        temp_graph = graph.clone()
        temp_graph.remove_component(cid)
        temp_graph.disconnect(last, mid)
        temp_graph.connect(last, end)
        for c in attached:
            temp_graph.disconnect(c, mid)
            temp_graph.connect(c, end)
        temp_graph.remove_net(mid)
        try:
            s_params, p_elapsed = extract_trunk_2port_s_parameters(temp_graph, 'in', None, run_prefix=run_prefix or 'gate_trunk_probe')
            pad=next((c for c in temp_graph.components.values() if c.params.get('interface_role')=='in_rf_interface'),None)
            pad_dims=(pad.params['W'],pad.params['L']) if pad else None
            search_res = search_optimal_trunk_dimensions(s_params, target['trajectory'], w_prior, l_prior,
                c_block_pf=config.IN_C_BLOCK_PF,rf_interface=pad_dims)
            graph.components[cid].params['W'] = search_res['best_w']
            graph.components[cid].params['L'] = search_res['best_l']
            pred_dist = search_res['predicted_max_distance']
            if growth_report is not None: growth_report.update(component_id=cid, seed=search_res)
            search_info = f"数值搜索({search_res['numeric_search_count']}次,耗时{search_res['search_elapsed_sec']:.2f}s,预测最差距离={pred_dist:.4f})"
        except Exception as e:
            graph.components[cid].params['W'] = w_prior
            graph.components[cid].params['L'] = 0.1 * lambda_g_mm(f, w_prior)
            pred_dist = float('nan')
            search_info = f"搜索异常降级({e})"
        prepare_junction_geometry(graph)
        residual=refine_complete_network(graph,'in',target['trajectory'],component_ids=[last,cid],
            max_evals=local_max_evals,report=correction_report,run_prefix=run_prefix)
        return math.isfinite(residual),f'输入主干尺寸(W={graph.components[cid].params["W"]},L={graph.components[cid].params["L"]}|{search_info}) 完整网络局部校正 Gamma={residual:.4f}'
    if any('sis_root' in c.lower() or 'stub' in c.lower() or 'trap' in c.lower()
           for c in graph.components):
        prepare_junction_geometry(graph)
        ids = [last,cid] if local_max_evals else ordered
        residual=refine_complete_network(graph,'in',target['trajectory'],component_ids=ids,
            complete_sweep=True,report=correction_report,run_prefix=run_prefix,max_evals=local_max_evals)
        return (math.isfinite(residual),f'输入主干{len(ordered)}节，完整网络区域距离={residual:.4f}')
    first=graph.components[ordered[0]]
    points={p['freq_ghz']:complex(p['r_opt'],p['x_opt']) for p in target['trajectory']}
    w,l,_,_=synthesize_srft_gate_cascade(points,first.params['W'],first.params['L'],len(ordered)-1)
    for c,wi,li in zip(ordered[1:],w,l): graph.components[c].params.update(W=wi,L=li)
    prepare_junction_geometry(graph)
    ids = [last,cid] if local_max_evals else ordered
    residual=refine_complete_network(graph,'in',target['trajectory'],component_ids=ids,
        complete_sweep=True,report=correction_report,run_prefix=run_prefix,max_evals=local_max_evals)
    return True,f'输入主干{len(ordered)}节，完整网络区域距离={residual:.4f}'


# ==============================================================================
# 顶刊规范精炼动宾别名 (Concise Scientific Production Rules · 修改点 #79)
# 严格遵守马尾辫准则: 就地复用底层已验证物理计算，不增加冗余中间层
# ==============================================================================
def grow_bias_choke(graph: CircuitGraph, generation: int = 1, freq_ghz: Optional[float] = None) -> Tuple[bool, str]:
    """规则 r_choke: 从单主干种子一次构建完整的两段输出偏置阶梯。"""
    return op_seed_output_bias_ladder(graph, generation=generation, freq_ghz=freq_ghz)


def grow_trunk_step(graph: CircuitGraph, generation: int = 2, freq_ghz: Optional[float] = None) -> Tuple[bool, str]:
    """规则 r_cascade: 公式初值主干阶梯自适应展开与等 Q 顺延"""
    return op_grow_decoupled_forward_q_contour(graph, generation=generation, freq_ghz=freq_ghz)


def mount_harmonic_stub(graph: CircuitGraph, generation: int = 3, freq_ghz: Optional[float] = None,
                        *, run_prefix: Optional[str] = None) -> Tuple[bool, str]:
    """规则 r_graft: 谐波调谐短路支节免切线咬合挂载与导纳吸收"""
    return op_mount_stepped_harmonic_stub(graph, generation=generation, freq_ghz=freq_ghz,
                                          run_prefix=run_prefix)
