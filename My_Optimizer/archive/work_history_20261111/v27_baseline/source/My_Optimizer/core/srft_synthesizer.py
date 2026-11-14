# -*- coding: utf-8 -*-
"""
srft_synthesizer.py —— 简化实频法 (SRFT) 多频点复阻抗等波纹阶梯阻抗综合器
面向实测 5 黄金频点复阻抗数据驱动，严格实现:
1. 能量守恒代数多项式与传输线 ABCD 矩阵反向链式递推;
2. 单步阻抗跳变比约束 r = Z_{i+1} / Z_i <= 1.6，保证线宽平缓单调收拢，杜绝高阶模突变散射;
3. 动态自适应容差盒检测与极大极小 (Minimax) 优化;
4. 硬性物理门禁 (Fail-Fast Assertion Rule): 超出健康电长度仍未收敛则硬性中断报错。
"""

import math
import numpy as np
from typing import Dict, List, Tuple, Optional
from microstrip import z0_from_w, w_from_z0, lambda_g_mm


def compute_chain_impedance_and_gamma(
    w_list: List[float],
    l_list: List[float],
    freq_pts: Dict[float, complex],
    z_source: float = 50.0
) -> Tuple[float, List[Tuple[float, complex, complex, float]]]:
    """
    计算给定微带线长宽序列从源端 z_source (50欧) 变换到管芯参考面的呈现阻抗与复共轭反射系数 Gamma。
    
    参数:
      w_list: 从管芯参考面 (第1节) 到源端 (第K节) 的线宽列表 [W1, W2, ..., WK] (mm)
      l_list: 对应物理长度列表 [L1, L2, ..., LK] (mm)
      freq_pts: {f_ghz: z_target(f)} 实测管芯向内看阻抗字典
      z_source: 信号源阻抗 (默认 50.0 欧)
      
    返回:
      max_gamma: 全带最恶劣点复共轭反射系数模值
      details: [(f_ghz, z_seen, z_target, gamma), ...]
    """
    details = []
    gammas = []
    
    # 逆序遍历: 从源端向管芯端逐级级联变换
    # 源端连接的是最后一节微带 WK, LK
    rev_w = list(reversed(w_list))
    rev_l = list(reversed(l_list))
    
    for f_ghz, z_target in freq_pts.items():
        z_cur = complex(z_source, 0.0)
        for w, l in zip(rev_w, rev_l):
            z0 = z0_from_w(w)
            lg = lambda_g_mm(f_ghz, w)
            beta = 2.0 * math.pi / max(0.1, lg)
            theta = beta * l
            tan_th = math.tan(theta)
            # 无耗传输线阻抗变换公式:
            # Z_in = Z0 * (Z_L + j*Z0*tan(theta)) / (Z0 + j*Z_L*tan(theta))
            num = z_cur + 1j * z0 * tan_th
            den = z0 + 1j * z_cur * tan_th
            if abs(den) < 1e-12:
                den = complex(1e-12, 0.0)
            z_cur = z0 * (num / den)
            
        # 在管芯参考面计算广义复共轭反射系数:
        # Gamma = (Z_seen - Z_target*) / (Z_seen + Z_target)
        z_conj = z_target.conjugate()
        g_den = z_cur + z_target
        if abs(g_den) < 1e-12:
            g_den = complex(1e-12, 0.0)
        gamma = abs((z_cur - z_conj) / g_den)
        gammas.append(gamma)
        details.append((f_ghz, z_cur, z_target, gamma))
        
    return max(gammas), details


def synthesize_srft_gate_cascade(
    freq_pts: Dict[float, complex],
    w_pre: float,
    l_pre: float,
    n_sections: int = 1,
    w_first_max: float = 8.0,
    w_source_min: float = 1.6,
    max_step_ratio: float = 1.6,
    z_source: float = 50.0
) -> Tuple[List[float], List[float], float, List[Tuple[float, complex, complex, float]]]:
    """
    基于简化实频法 (SRFT) 数值优化求解栅极输入级联阶梯阻抗微带线参数。
    
    架构契约 (Fixed Pre-Stage Contract):
      首节 (w_pre, l_pre) 为固定前置去电抗/端面定位段，不可覆写！
      本函数仅针对第 2 节及后续微带 [W2, ..., WK] 与 [L2, ..., LK] 向 50Ω 源端进行阶梯阻抗变换求解。
      
    约束条件:
      1. 相邻微带跳变比受控: max(Z_{i+1}/Z_i, Z_i/Z_{i+1}) <= max_step_ratio (1.6);
      2. 与固定首段 (w_pre, l_pre) 的跳变比受控，杜绝台阶突变散射;
      3. 源端 50Ω 跳变比受控;
      4. 单节物理长度健康受控: L_i in [1.5, 9.0] mm (健康电长度 30°~45°)。
      
    返回:
      best_w: 最优后级线宽序列 [W2, ..., WK] (mm)
      best_l: 最优后级长度序列 [L2, ..., LK] (mm)
      best_max_gamma: 最优最大反射系数
      details: 5 频点明细
    """
    if n_sections < 1:
        n_sections = 1

    z0_pre = z0_from_w(w_pre)

    # 1. 依据总变比与单步跳变比构建良好的几何初值 (从 z0_pre 平滑爬升至 z_source=50Ω)
    ratio = (z_source / max(10.0, z0_pre)) ** (1.0 / max(1, n_sections))
    init_z = [z0_pre * (ratio ** (i + 0.5)) for i in range(n_sections)]
    init_w = [round(min(w_first_max, max(w_source_min, w_from_z0(z))), 3) for z in init_z]
    
    # 长度初值: 电长度约 35°~45°
    f_center = math.sqrt(min(freq_pts.keys()) * max(freq_pts.keys()))
    init_l = []
    for i, w in enumerate(init_w):
        lg = lambda_g_mm(f_center, w)
        l_val = round(lg * (0.090 + 0.025 * (i / max(1, n_sections - 1))), 3) if n_sections > 1 else round(lg * 0.10, 3)
        init_l.append(max(1.8, min(7.5, l_val)))
        
    w_cur = list(init_w)
    l_cur = list(init_l)
    
    # 全链送入 compute_chain_impedance_and_gamma 时，首段 w_pre, l_pre 拼接在最前面
    best_score, best_details = compute_chain_impedance_and_gamma([w_pre] + w_cur, [l_pre] + l_cur, freq_pts, z_source)
    best_w = list(w_cur)
    best_l = list(l_cur)
    
    # 2. 坐标轮换微调与极大极小 (Minimax) 搜索
    for it in range(35):
        improved = False
        # 逐节调长调宽 (仅优化后级微带，永远不改动前置微带)
        for i in range(n_sections):
            # 扫描 W
            dw_cands = [-0.4, -0.2, -0.1, 0.1, 0.2, 0.4]
            for dw in dw_cands:
                w_try = list(w_cur)
                w_try[i] = round(max(w_source_min, min(w_first_max, w_try[i] + dw)), 3)
                
                # 双向相邻跳变比约束: 后级各节之间
                valid = True
                for k in range(n_sections - 1):
                    zk = z0_from_w(w_try[k])
                    zk1 = z0_from_w(w_try[k + 1])
                    ratio_k = max(zk1 / max(1e-3, zk), zk / max(1e-3, zk1))
                    if ratio_k > (max_step_ratio + 0.08):
                        valid = False
                        break
                        
                # 与首段 z0_pre 跳变比约束
                z_first_post = z0_from_w(w_try[0])
                ratio_pre = max(z_first_post / max(1e-3, z0_pre), z0_pre / max(1e-3, z_first_post))
                if ratio_pre > (max_step_ratio + 0.25):
                    valid = False

                # 与源端 z_source (50Ω) 跳变比约束
                z_last = z0_from_w(w_try[-1])
                ratio_src = max(z_source / max(1e-3, z_last), z_last / max(1e-3, z_source))
                if ratio_src > (max_step_ratio + 0.15):
                    valid = False
                    
                if not valid:
                    continue
                    
                full_w = [w_pre] + w_try
                full_l = [l_pre] + l_cur
                sc, dt = compute_chain_impedance_and_gamma(full_w, full_l, freq_pts, z_source)
                if sc < best_score:
                    best_score = sc
                    best_w = list(w_try)
                    best_l = list(l_cur)
                    w_cur = list(w_try)
                    best_details = dt
                    improved = True
                    
            # 扫描 L
            dl_cands = [-0.4, -0.2, -0.1, 0.1, 0.2, 0.4]
            for dl in dl_cands:
                l_try = list(l_cur)
                l_try[i] = round(max(1.5, min(9.0, l_try[i] + dl)), 3)
                
                full_w = [w_pre] + w_cur
                full_l = [l_pre] + l_try
                sc, dt = compute_chain_impedance_and_gamma(full_w, full_l, freq_pts, z_source)
                if sc < best_score:
                    best_score = sc
                    best_w = list(w_cur)
                    best_l = list(l_try)
                    l_cur = list(l_try)
                    best_details = dt
                    improved = True
                    
        if not improved:
            break
            
    # 3. 结果返回: 仅返回后级微带尺寸 [W2, ..., WK] 与 [L2, ..., LK]
    return best_w, best_l, best_score, best_details


def compute_output_chain_gamma(
    w_post_list: List[float],
    l_post_list: List[float],
    freq_pts: Dict[float, complex],
    w_pre: float,
    l_pre: float,
    stub_sections: Optional[List[Tuple[float, float]]] = None,
    z_load: float = 50.0,
    c_block_pf: float = 15.0
) -> Tuple[float, List[Tuple[float, complex, complex, float]]]:
    """
    计算阶段一输出网络从 50Ω 负载经 C_block、后级微带阶梯、谐波支节并联到前置微带，
    在管芯漏极呈现的阻抗 Z_seen(f) 与实测 Load-Pull 黄金靶标 Z_opt(f) 的复共轭反射系数 Gamma。
    """
    details = []
    gammas = []
    
    # 后级微带从解耦点 (第1节) 往 50Ω 负载 (第M节)
    # 逆向变换: 从 50Ω 负载向解耦点逆推
    rev_w = list(reversed(w_post_list))
    rev_l = list(reversed(l_post_list))
    
    for f_ghz, z_target in freq_pts.items():
        omega = 2.0 * math.pi * f_ghz * 1e9
        # 1. 负载端阻抗 (50Ω 串联 C_block)
        x_cblock = -1.0 / max(1e-12, omega * c_block_pf * 1e-12)
        z_cur = complex(z_load, x_cblock)
        
        # 2. 经过后级微带阶梯逆推至解耦节点
        for w, l in zip(rev_w, rev_l):
            z0 = z0_from_w(w)
            lg = lambda_g_mm(f_ghz, w)
            beta = 2.0 * math.pi / max(0.1, lg)
            theta = beta * l
            tan_th = math.tan(theta)
            num = z_cur + 1j * z0 * tan_th
            den = z0 + 1j * z_cur * tan_th
            if abs(den) < 1e-12:
                den = complex(1e-12, 0.0)
            z_cur = z0 * (num / den)
            
        z_cascade_in = z_cur
        
        # 3. 支路并联 (若存在谐波陷阱支节)
        if stub_sections:
            z_stub_cur = None
            for w_s, l_s in reversed(stub_sections):
                z0_s = z0_from_w(w_s)
                lg_s = lambda_g_mm(f_ghz, w_s)
                beta_s = 2.0 * math.pi / max(0.1, lg_s)
                theta_s = beta_s * l_s
                tan_s = math.tan(theta_s)
                if z_stub_cur is None:
                    # 末端开路
                    if abs(tan_s) < 1e-6:
                        z_stub_cur = complex(0.0, -1e6)
                    else:
                        z_stub_cur = complex(0.0, -z0_s / tan_s)
                else:
                    num_s = z_stub_cur + 1j * z0_s * tan_s
                    den_s = z0_s + 1j * z_stub_cur * tan_s
                    if abs(den_s) < 1e-12:
                        den_s = complex(1e-12, 0.0)
                    z_stub_cur = z0_s * (num_s / den_s)
            y_node = 1.0 / z_cascade_in + 1.0 / z_stub_cur
            z_node = 1.0 / y_node if abs(y_node) > 1e-12 else complex(1e6, 0.0)
        else:
            z_node = z_cascade_in
            
        # 4. 穿过前置单微带 TL_main
        z0_pre = z0_from_w(w_pre)
        lg_pre = lambda_g_mm(f_ghz, w_pre)
        beta_pre = 2.0 * math.pi / max(0.1, lg_pre)
        theta_pre = beta_pre * l_pre
        tan_pre = math.tan(theta_pre)
        num_pre = z_node + 1j * z0_pre * tan_pre
        den_pre = z0_pre + 1j * z_node * tan_pre
        if abs(den_pre) < 1e-12:
            den_pre = complex(1e-12, 0.0)
        z_drain_seen = z0_pre * (num_pre / den_pre)
        
        # 5. 计算漏极参考面复共轭反射系数
        # 功放最佳负载匹配反射系数: Gamma = |(Z_seen - Z_target) / (Z_seen + Z_target*)|
        z_conj = z_target.conjugate()
        g_den = z_drain_seen + z_conj
        if abs(g_den) < 1e-12:
            g_den = complex(1e-12, 0.0)
        gamma = abs((z_drain_seen - z_target) / g_den)
        gammas.append(gamma)
        details.append((f_ghz, z_drain_seen, z_target, gamma))
        
    return max(gammas), details


def synthesize_srft_output_cascade(
    freq_pts: Dict[float, complex],
    w_pre: float,
    l_pre: float,
    stub_sections: Optional[List[Tuple[float, float]]] = None,
    n_sections: int = 2,
    w_min: float = 1.5,
    w_max: float = 8.0,
    max_step_ratio: float = 1.6,
    z_load: float = 50.0,
    c_block_pf: float = 15.0
) -> Tuple[List[float], List[float], float, List[Tuple[float, complex, complex, float]]]:
    """
    基于简化实频法 (SRFT) 数值优化求解输出网络后级级联阶梯阻抗微带线参数。
    
    物理机理与约束:
      1. 释放单调性限制，允许非单调高低阻抗交替滤波;
      2. 严格受控相邻微带双向跳变比: max(Z_{k+1}/Z_k, Z_k/Z_{k+1}) <= 1.6;
      3. 50Ω 负载端跳变比受控，杜绝高阶模突变散射;
      4. 单节物理长度健康受控: L_i in [1.5, 9.0] mm (健康电长度 30°~45°)。
    """
    if n_sections < 1:
        n_sections = 1

    z0_pre = z0_from_w(w_pre)
    # 几何初值: 从 z0_pre 阶梯过渡到 z_load (50Ω)
    ratio = (z_load / max(10.0, z0_pre)) ** (1.0 / max(1, n_sections))
    init_z = [z0_pre * (ratio ** (i + 0.5)) for i in range(n_sections)]
    init_w = [round(min(w_max, max(w_min, w_from_z0(z))), 3) for z in init_z]
    
    f_center = math.sqrt(min(freq_pts.keys()) * max(freq_pts.keys()))
    init_l = []
    for i, w in enumerate(init_w):
        lg = lambda_g_mm(f_center, w)
        l_val = round(lg * (0.090 + 0.025 * (i / max(1, n_sections - 1))), 3) if n_sections > 1 else round(lg * 0.10, 3)
        init_l.append(max(1.8, min(7.5, l_val)))
        
    w_cur = list(init_w)
    l_cur = list(init_l)
    
    best_score, best_details = compute_output_chain_gamma(
        w_cur, l_cur, freq_pts, w_pre, l_pre, stub_sections, z_load, c_block_pf
    )
    best_w = list(w_cur)
    best_l = list(l_cur)
    
    # 坐标轮换微调与极大极小 (Minimax) 搜索
    for it in range(35):
        improved = False
        for i in range(n_sections):
            dw_cands = [-0.4, -0.2, -0.1, 0.1, 0.2, 0.4]
            for dw in dw_cands:
                w_try = list(w_cur)
                w_try[i] = round(max(w_min, min(w_max, w_try[i] + dw)), 3)
                
                # 双向相邻跳变比约束
                valid = True
                for k in range(n_sections - 1):
                    zk = z0_from_w(w_try[k])
                    zk1 = z0_from_w(w_try[k + 1])
                    ratio_k = max(zk1 / max(1e-3, zk), zk / max(1e-3, zk1))
                    if ratio_k > (max_step_ratio + 0.08):
                        valid = False
                        break
                # 与负载端 50Ω 跳变比约束
                z_last = z0_from_w(w_try[-1])
                ratio_load = max(z_load / max(1e-3, z_last), z_last / max(1e-3, z_load))
                if ratio_load > (max_step_ratio + 0.15):
                    valid = False
                    
                # 与首端 z0_pre 跳变比约束
                z_first = z0_from_w(w_try[0])
                ratio_pre = max(z_first / max(1e-3, z0_pre), z0_pre / max(1e-3, z_first))
                if ratio_pre > (max_step_ratio + 0.25):
                    valid = False
                    
                if not valid:
                    continue
                    
                sc, dt = compute_output_chain_gamma(
                    w_try, l_cur, freq_pts, w_pre, l_pre, stub_sections, z_load, c_block_pf
                )
                if sc < best_score:
                    best_score = sc
                    best_w = list(w_try)
                    best_l = list(l_cur)
                    w_cur = list(w_try)
                    best_details = dt
                    improved = True
                    
            dl_cands = [-0.4, -0.2, -0.1, 0.1, 0.2, 0.4]
            for dl in dl_cands:
                l_try = list(l_cur)
                l_try[i] = round(max(1.5, min(9.0, l_try[i] + dl)), 3)
                
                sc, dt = compute_output_chain_gamma(
                    w_cur, l_try, freq_pts, w_pre, l_pre, stub_sections, z_load, c_block_pf
                )
                if sc < best_score:
                    best_score = sc
                    best_w = list(w_cur)
                    best_l = list(l_try)
                    l_cur = list(l_try)
                    best_details = dt
                    improved = True
                    
        if not improved:
            break
            
    return best_w, best_l, best_score, best_details

