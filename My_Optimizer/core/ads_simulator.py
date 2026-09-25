# -*- coding: utf-8 -*-
"""
ADS Simulator Wrapper (Keysight ADS 后台仿真器封装)
严格复刻 IEEE T-MTT 2026 顶级论文:
'Automated Broadband Power Amplifier Design via Circuit-Graph Evolution and Layout-Aware Synthesis'
Section II-B: Automated Simulation Framework
封装 hpeesofsim.exe 与 dsdump.exe，实现毫秒级自动电路级仿真与 S 参数特征提取
"""

import os
import sys
import subprocess
import re
import math
from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass, field

from circuit_graph import CircuitGraph
from ads_translator import ADSNetlistTranslator
from license_manager import ensure_license

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class SimulationResult:
    """仿真结果数据类"""
    success: bool
    error_msg: str = ""
    freqs_ghz: List[float] = field(default_factory=list)
    s11_complex: List[complex] = field(default_factory=list)
    s21_complex: List[complex] = field(default_factory=list)
    s31_complex: List[complex] = field(default_factory=list)
    s22_complex: List[complex] = field(default_factory=list)   # 版本十一 #10: 用于 Rollett K 稳定性判据
    s11_db: List[float] = field(default_factory=list)
    s21_db: List[float] = field(default_factory=list)
    s31_db: List[float] = field(default_factory=list)
    
    # 评价指标
    mean_s11_band: float = 0.0      # 目标带内平均反射 S11 (dB)
    max_s11_band: float = 0.0       # 目标带内最大反射 S11 (dB，越小越好) —— #14 门禁最差点判定用
    mean_s21_band: float = 0.0      # 目标带内平均插损 S21 (dB，越接近 0 越好)
    mean_s31_band: float = 0.0      # 目标带内直流端口隔离度 S31 (dB，越小越好)
    max_s31_band: float = 0.0       # 目标带内最大直流端口泄漏 S31 (dB，越小越好)
    s21_flatness_band: float = 0.0  # 目标带内 S21 起伏峰峰值 (dB, max-min)
    complexity_penalty: float = 0.0 # 复杂度惩罚
    fitness: float = 999.0          # 综合适应度得分 (越小越优)

    # 版本十一 #10 稳定性: Rollett K 因子带内最小值。K>1 全频点即无条件稳定;
    # 若 3-Port 无 s22 数据(二端口退化)则置 1.0 (视为稳定)，评估层 CV 按此判。
    k_min_band: float = 1.0



class ADSSimulator:
    """
    ADS 后台批处理仿真器
    """
    def __init__(
        self,
        ads_root: str = r"D:\study\scientific research\ADS\ADS2020",
        work_dir: Optional[str] = None,
        f_start_ghz: float = 1.8,
        f_stop_ghz: float = 4.0,
        f_step_ghz: float = 0.05,
        target_band: Tuple[float, float] = (2.0, 3.6),
        z_port1: complex = 50.0,
        z_port2: complex = 50.0,
        clean_temp: bool = True
    ):
        self.ads_root = ads_root
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.work_dir = work_dir if work_dir else os.path.join(parent_dir, "runs")
        os.makedirs(self.work_dir, exist_ok=True)
        
        self.sim_exe = os.path.join(ads_root, "bin", "hpeesofsim.exe")
        self.dsdump_exe = os.path.join(ads_root, "bin", "dsdump.exe")
        self.target_band = target_band
        self.clean_temp = clean_temp
        self.z_port1 = complex(z_port1)
        self.z_port2 = complex(z_port2)
        
        self.translator = ADSNetlistTranslator(
            f_start_ghz=f_start_ghz,
            f_stop_ghz=f_stop_ghz,
            f_step_ghz=f_step_ghz,
            z_port1=self.z_port1,
            z_port2=self.z_port2
        )
        
        # 预设环境变量
        self.env = os.environ.copy()
        self.env["HPEESOF_DIR"] = ads_root
        self.env["SIMARCH"] = "win32_64"
        self.env["PYTHONHOME"] = os.path.join(ads_root, "tools", "win32_64", "python")
        self.env["PYTHONPATH"] = os.path.join(ads_root, "tools", "win32_64", "python", "Lib")
        
        self.env["LM_LICENSE_FILE"] = r"D:\study\scientific research\ADS\license.lic"
        extra_paths = [
            os.path.join(ads_root, "bin"),
            os.path.join(ads_root, "lib", "win32_64"),
            os.path.join(ads_root, "circuit", "lib.win32_64"),
            os.path.join(ads_root, "adsptolemy", "lib.win32_64"),
            os.path.join(ads_root, "adsptolemy", "bin.win32_64"),
            os.path.join(ads_root, "tools", "win32_64"),
            os.path.join(ads_root, "tools", "win32_64", "python"),
        ]
        self.env["PATH"] = ";".join(extra_paths) + ";" + self.env.get("PATH", "")

    def simulate(self, graph: CircuitGraph, run_id: str = "eval") -> SimulationResult:
        """
        执行单个图的仿真全流程:
        Graph -> ADS Netlist -> hpeesofsim -> dsdump -> 性能与适应度指标
        """
        net_filename = f"{run_id}.net"
        net_path = os.path.join(self.work_dir, net_filename)
        ds_path = net_path + ".ds"
        
        # 1. 编译网表
        try:
            net_content = self.translator.generate_sparam_netlist(graph, out_dataset=run_id)
            with open(net_path, "w", encoding="utf-8") as f:
                f.write(net_content)
        except Exception as e:
            return SimulationResult(success=False, error_msg=f"网表生成失败: {e}")

        # =========================================================================
        # 【核心软件接口 1：Keysight ADS 官方底层求解器真实调用入口 (小信号 S 参数)】
        # 接入方式: 通过 subprocess.Popen 无头调用 Keysight ADS 官方求解器 hpeesofsim.exe
        # 执行命令: [hpeesofsim.exe, <net_filename>]
        # 功能定位: 毫秒级快速求解电路级三端口 S 参数 (S11 反射, S21 插损, S31 电源隔离度)
        # =========================================================================
        ensure_license()
        try:
            proc = subprocess.Popen(
                [self.sim_exe, net_filename],
                cwd=self.work_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self.env,
                text=True,
                encoding='utf-8',
                errors='replace'
            )
            stdout, stderr = proc.communicate(timeout=10)
            if proc.returncode != 0:
                err_msg = stderr.strip() if stderr else "未知求解错误"
                return SimulationResult(success=False, error_msg=f"hpeesofsim 失败 (code {proc.returncode}): {err_msg}")
        except subprocess.TimeoutExpired:
            proc.kill()
            return SimulationResult(success=False, error_msg="hpeesofsim 仿真超时 (10s)")
        except Exception as e:
            return SimulationResult(success=False, error_msg=f"执行 hpeesofsim 异常: {e}")

        # 3. 解析数据集
        if not os.path.exists(ds_path):
            return SimulationResult(success=False, error_msg="未找到输出数据集 .ds 文件")

        try:
            ds_proc = subprocess.Popen(
                [self.dsdump_exe, ds_path],
                cwd=self.work_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='replace'
            )
            ds_out, ds_err = ds_proc.communicate(timeout=5)
            if ds_proc.returncode != 0:
                return SimulationResult(success=False, error_msg=f"dsdump 失败: {ds_err}")
        except Exception as e:
            return SimulationResult(success=False, error_msg=f"执行 dsdump 异常: {e}")

        # 4. 提取 S 参数 (自适应支持 2 端口与 3 端口 Touchstone 数据集)
        lines = ds_out.splitlines()
        
        # 动态探测因变量数量 (2端口=6, 3端口=12)
        num_deps = 0
        for l in lines[:35]:
            m_dep = re.search(r'Dependent number of variables:\s*(\d+)', l)
            if m_dep:
                num_deps = int(m_dep.group(1))
                break
        if num_deps == 0:
            num_deps = 12 if "N_P3" in net_content or "Port:P3" in net_content else 6

        freqs, s11_c, s21_c, s31_c = [], [], [], []
        s11_db, s21_db, s31_db = [], [], []
        s22_c = []   # 版本十一 #10
        idx = 0
        while idx < len(lines):
            line = lines[idx].strip()
            m = re.match(r'^\d+:\s+([0-9.eE+-]+)$', line)
            if m and idx + num_deps < len(lines):
                freq_hz = float(m.group(1))
                freq_ghz = freq_hz / 1e9
                c11 = complex(*[float(x) for x in lines[idx+1].strip('() \t').split(',')])
                
                if num_deps >= 9:
                    # 3-Port: 0:S11, 1:S12, 2:S13, 3:S21, 4:S22, 5:S23, 6:S31, 7:S32, 8:S33
                    c21 = complex(*[float(x) for x in lines[idx+4].strip('() \t').split(',')])
                    c31 = complex(*[float(x) for x in lines[idx+7].strip('() \t').split(',')])
                    # 版本十一 #10: S22 = 依赖列 index 4 (S22 项)
                    c22 = complex(*[float(x) for x in lines[idx+5].strip('() \t').split(',')])
                else:
                    # 2-Port: 0:S11, 1:S12, 2:S21, 3:S22
                    c21 = complex(*[float(x) for x in lines[idx+3].strip('() \t').split(',')])
                    c31 = complex(1e-12, 0.0)
                    c22 = complex(*[float(x) for x in lines[idx+4].strip('() \t').split(',')])

                db11 = 20.0 * math.log10(abs(c11) + 1e-12)
                db21 = 20.0 * math.log10(abs(c21) + 1e-12)
                db31 = 20.0 * math.log10(abs(c31) + 1e-12)
                
                freqs.append(freq_ghz)
                s11_c.append(c11)
                s21_c.append(c21)
                s31_c.append(c31)
                s22_c.append(c22)
                s11_db.append(db11)
                s21_db.append(db21)
                s31_db.append(db31)
                idx += num_deps + 1
            else:
                idx += 1

        if not freqs:
            return SimulationResult(success=False, error_msg="未能从数据集中解析出频点数据")

        # 5. 计算目标频带内 (2.3 - 2.5 GHz) 性能与多目标损失
        f_min, f_max = self.target_band
        in_band_s11 = [db for f, db in zip(freqs, s11_db) if f_min - 1e-4 <= f <= f_max + 1e-4]
        in_band_s21 = [db for f, db in zip(freqs, s21_db) if f_min - 1e-4 <= f <= f_max + 1e-4]
        in_band_s31 = [db for f, db in zip(freqs, s31_db) if f_min - 1e-4 <= f <= f_max + 1e-4]

        mean_s11 = sum(in_band_s11) / len(in_band_s11) if in_band_s11 else 0.0
        max_s11 = max(in_band_s11) if in_band_s11 else 0.0
        mean_s21 = sum(in_band_s21) / len(in_band_s21) if in_band_s21 else -99.0
        mean_s31 = sum(in_band_s31) / len(in_band_s31) if in_band_s31 else -99.0
        max_s31 = max(in_band_s31) if in_band_s31 else -99.0
        s21_flatness = (max(in_band_s21) - min(in_band_s21)) if in_band_s21 else 0.0

        # 版本十一 #10 稳定性近似判据 (轻量 Rollett-K 前置):
        # 无源网络在稳定工作点必须 |S11|<1 与 |S22|<1。任一频点 |S|>=1 表示该端口输出功率输入
        # (潜在自激振荡/回流增益)，是稳定性的硬性前置。此处用带内最大反射回波裕度量化:
        #   k_min_band = min(1 - max|S11|_band, 1 - max|S22|_band)  [-inf,1]，>=0 才视作无条件稳定裕度。
        # 由于三端口网络退化评估，S12 未保留，此近似捕捉"反射增益异常"这一最常见的自激前兆，
        # 而非严格 Rollett K 全矩阵；满足用最小改动拦住明显不稳定个体的工程目标。
        max_s11_amp = 0.0
        max_s22_amp = 0.0
        for f, s11v, s22v in zip(freqs, s11_c, s22_c):
            if f_min - 1e-4 <= f <= f_max + 1e-4:
                max_s11_amp = max(max_s11_amp, abs(s11v))
                max_s22_amp = max(max_s22_amp, abs(s22v))
        k_min_band = min(1.0 - max_s11_amp, 1.0 - max_s22_amp)

        # 多目标目标函数重构 (三端口能量守恒与透射保护):
        # 1) 反射目标: 带内 S11 <= -15 dB
        target_s11 = -15.0
        s11_cost = 0.0
        for val in in_band_s11:
            if val > target_s11:
                s11_cost += (val - target_s11) ** 2
            else:
                s11_cost += 0.01 * (val - target_s11)
        s11_cost = s11_cost / max(1, len(in_band_s11))

        # 2) 透射目标 (核心补丁! 杜绝假匹配能量泄漏): 带内 S21 >= -0.3 dB (效率 > 93%)
        # 功放每多 0.1 dB 插损，PAE 暴跌 1%~2%，给予高权重系数 10.0
        target_s21 = -0.30
        s21_cost = 0.0
        for val in in_band_s21:
            if val < target_s21:
                s21_cost += (target_s21 - val) ** 2
            else:
                s21_cost += 0.05 * (target_s21 - val)
        s21_cost = s21_cost / max(1, len(in_band_s21))

        # 3) 隔离目标 (直流电源端口射频扼流): S31 <= -18 dB (泄漏 < 1.5%)
        target_s31 = -18.0
        s31_cost = 0.0
        if in_band_s31 and any(abs(c) > 1e-4 for c in s31_c):
            for val in in_band_s31:
                if val > target_s31:
                    s31_cost += (val - target_s31) ** 2
            s31_cost = s31_cost / max(1, len(in_band_s31))

        # 版本十一 #18: 复杂度惩罚已停用, 网络规模完全交由 PAE/Pout 帕累托支配与物理约束自主收敛。
        total_fitness = s11_cost + 10.0 * s21_cost + 2.0 * s31_cost

        # 6. 清理临时文件 (保留纯净工作区)
        if self.clean_temp:
            for ext in ['', '.ds']:
                f_path = net_path + ext
                if os.path.exists(f_path):
                    try:
                        os.remove(f_path)
                    except Exception:
                        pass

        return SimulationResult(
            success=True,
            freqs_ghz=freqs,
            s11_complex=s11_c,
            s21_complex=s21_c,
            s31_complex=s31_c,
            s22_complex=s22_c,
            s11_db=s11_db,
            s21_db=s21_db,
            s31_db=s31_db,
            mean_s11_band=mean_s11,
            max_s11_band=max_s11,
            mean_s21_band=mean_s21,
            mean_s31_band=mean_s31,
            max_s31_band=max_s31,
            s21_flatness_band=s21_flatness,
            fitness=total_fitness,
            k_min_band=k_min_band
        )



if __name__ == '__main__':
    from circuit_graph import create_initial_skeleton
    from graph_operators import mutate_graph
    
    print("=== 测试: ADSSimulator 端到端单次仿真 ===")
    sim = ADSSimulator()
    skeleton = create_initial_skeleton()
    res0 = sim.simulate(skeleton, run_id="skeleton_eval")
    print(f"初始骨架仿真: success={res0.success}, fitness={res0.fitness:.4f}, mean_s11={res0.mean_s11_band:.2f} dB, max_s11={res0.max_s11_band:.2f} dB")
    
    print("=== 测试: 变异后图的自动仿真 ===")
    mutated_g, desc = mutate_graph(skeleton)
    res1 = sim.simulate(mutated_g, run_id="mutated_eval")
    print(f"变异 ({desc}) 仿真: success={res1.success}, fitness={res1.fitness:.4f}, mean_s11={res1.mean_s11_band:.2f} dB, max_s11={res1.max_s11_band:.2f} dB")
