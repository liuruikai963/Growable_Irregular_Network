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
from graph_operators import calculate_complexity_penalty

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
    s11_db: List[float] = field(default_factory=list)
    s21_db: List[float] = field(default_factory=list)
    
    # 评价指标
    mean_s11_band: float = 0.0      # 目标带内 (2.3-2.5 GHz) 平均 S11 (dB)
    max_s11_band: float = 0.0       # 目标带内最大反射 S11 (dB，越小越好)
    mean_s21_band: float = 0.0      # 目标带内平均插损 S21 (dB，越接近 0 越好)
    complexity_penalty: float = 0.0 # 复杂度惩罚
    fitness: float = 999.0          # 综合适应度得分 (越小越优)


class ADSSimulator:
    """
    ADS 后台批处理仿真器
    """
    def __init__(
        self,
        ads_root: str = r"D:\study\scientific research\ADS\ADS2020",
        work_dir: Optional[str] = None,
        f_start_ghz: float = 2.0,
        f_stop_ghz: float = 3.0,
        f_step_ghz: float = 0.05,
        target_band: Tuple[float, float] = (2.3, 2.5),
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

        # 2. 调用 ADS 求解器
        try:
            proc = subprocess.Popen(
                [self.sim_exe, net_filename],
                cwd=self.work_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self.env,
                text=True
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
                text=True
            )
            ds_out, ds_err = ds_proc.communicate(timeout=5)
            if ds_proc.returncode != 0:
                return SimulationResult(success=False, error_msg=f"dsdump 失败: {ds_err}")
        except Exception as e:
            return SimulationResult(success=False, error_msg=f"执行 dsdump 异常: {e}")

        # 4. 提取 S 参数
        freqs, s11_c, s21_c, s11_db, s21_db = [], [], [], [], []
        lines = ds_out.splitlines()
        idx = 0
        while idx < len(lines):
            line = lines[idx].strip()
            m = re.match(r'^\d+:\s+([0-9.eE+-]+)$', line)
            if m:
                freq_hz = float(m.group(1))
                freq_ghz = freq_hz / 1e9
                s11_re, s11_im = [float(x) for x in lines[idx+1].strip('() \t').split(',')]
                # lines[idx+2] is S12
                s21_re, s21_im = [float(x) for x in lines[idx+3].strip('() \t').split(',')]
                # lines[idx+4] is S22
                c11 = complex(s11_re, s11_im)
                c21 = complex(s21_re, s21_im)
                db11 = 20.0 * math.log10(abs(c11) + 1e-12)
                db21 = 20.0 * math.log10(abs(c21) + 1e-12)
                
                freqs.append(freq_ghz)
                s11_c.append(c11)
                s21_c.append(c21)
                s11_db.append(db11)
                s21_db.append(db21)
                idx += 7
            else:
                idx += 1

        if not freqs:
            return SimulationResult(success=False, error_msg="未能从数据集中解析出频点数据")

        # 5. 计算目标频带内 (2.3 - 2.5 GHz) 性能与损失
        f_min, f_max = self.target_band
        in_band_s11 = [db for f, db in zip(freqs, s11_db) if f_min - 1e-4 <= f <= f_max + 1e-4]
        in_band_s21 = [db for f, db in zip(freqs, s21_db) if f_min - 1e-4 <= f <= f_max + 1e-4]

        mean_s11 = sum(in_band_s11) / len(in_band_s11) if in_band_s11 else 0.0
        max_s11 = max(in_band_s11) if in_band_s11 else 0.0
        mean_s21 = sum(in_band_s21) / len(in_band_s21) if in_band_s21 else -99.0

        # 论文目标函数设计 (Section II-C, 公式 4-6):
        # 1) 带内反射越低越好 (希望 S11 <= -15 dB)
        #    超标惩罚: sum(max(0, S11 - (-15 dB))^2)
        target_s11 = -15.0
        rf_cost = 0.0
        for val in in_band_s11:
            if val > target_s11:
                rf_cost += (val - target_s11) ** 2
            else:
                # 即使达标，也给予微弱的优化梯度
                rf_cost += 0.01 * (val - target_s11)
        rf_cost = rf_cost / max(1, len(in_band_s11))

        # 2) 复杂度惩罚 (公式 6): kappa * max(0, n - n0)
        c_penalty = calculate_complexity_penalty(graph)

        total_fitness = rf_cost + c_penalty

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
            s11_db=s11_db,
            s21_db=s21_db,
            mean_s11_band=mean_s11,
            max_s11_band=max_s11,
            mean_s21_band=mean_s21,
            complexity_penalty=c_penalty,
            fitness=total_fitness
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
