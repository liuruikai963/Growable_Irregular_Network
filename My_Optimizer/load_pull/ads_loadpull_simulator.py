# -*- coding: utf-8 -*-
"""
ADS Load-Pull Simulator
生成特定负载阻抗 ZL = RL + jXL 的大信号 HB 网表，驱动 hpeesofsim 求解并提取非线性指标
"""
import os
import sys
import math
import re
import subprocess
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple

# 适配作为 My_Optimizer/load_pull 模块运行
LOAD_PULL_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(LOAD_PULL_DIR)
CORE_DIR = os.path.join(MY_OPT_DIR, "core")
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
for p in (MY_OPT_DIR, CORE_DIR, PROJECT_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from license_manager import ensure_license, ads_environment, check_solver_license, ADSLicenseError
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class LoadPullPointResult:
    """单个阻抗点的大信号 HB 仿真结果"""
    r_load: float
    x_load: float
    success: bool
    error_msg: str = ""
    
    pin_list: List[float] = field(default_factory=list)
    pout_list: List[float] = field(default_factory=list)
    pae_list: List[float] = field(default_factory=list)
    gain_list: List[float] = field(default_factory=list)
    pdc_list: List[float] = field(default_factory=list)
    
    # 锚点性能指标
    pae_at_anchor_pae: float = 0.0      # config.PIN_ANCHOR_PAE
    pout_at_anchor_pae: float = 0.0
    gain_at_anchor_pae: float = 0.0
    
    pae_at_anchor_pout: float = 0.0     # config.PIN_ANCHOR_POUT
    pout_at_anchor_pout: float = 0.0
    pdc_at_anchor_pout: float = 0.0
    
    max_pae: float = 0.0                # 全 Pin 扫描范围内的峰值 PAE (%)
    max_pout: float = 0.0               # 全 Pin 扫描范围内的最大 Pout (dBm)


class ADSLoadPullSimulator:
    """ADS 批量负载牵引求解器"""
    def __init__(self, work_dir: Optional[str] = None):
        self.work_dir = work_dir if work_dir else os.path.join(LOAD_PULL_DIR, "runs")
        os.makedirs(self.work_dir, exist_ok=True)
        
        self.sim_exe = os.path.join(config.ADS_ROOT, "bin", "hpeesofsim.exe")
        self.dsdump_exe = os.path.join(config.ADS_ROOT, "bin", "dsdump.exe")
        self.cgh40_lib = config.CGH40_LIB_PATH.replace("\\", "/")
        
        self.env = ads_environment()

        
        self._ensure_adslibconfig()

    def _ensure_adslibconfig(self):
        cfg_path = os.path.join(self.work_dir, "ADSlibconfig")
        with open(cfg_path, "w", encoding="utf-8") as f:
            f.write(f"CGH40_r6\t{self.cgh40_lib}\n")

    def build_netlist(self, r_load: float, x_load: float, run_id: str,
                      f0_ghz: Optional[float] = None, harmonic_overrides=None) -> str:
        """External 50-ohm source/load with independent harmonic ideal tuners."""
        from ideal_tuner import source_drive_netlist, tuner_netlist
        freq = f0_ghz if f0_ghz is not None else math.sqrt(config.TARGET_BAND[0]*config.TARGET_BAND[1])
        source = source_drive_netlist(freq)
        load = tuner_netlist('Load_Tuner', 'N_load_tuner', 'N_load_probe',
                             complex(r_load, x_load), 'load', harmonic_overrides)
        return f"""; ADS ideal load-pull at package drain; harmonic bins prescribed independently
Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes
RFpower={config.PIN_DBM}
RFfreq={freq:.15g} GHz
Vhigh={config.VDS_VOLTAGE}
Vlow={config.VGS_VOLTAGE}
SweepPlan:Plan_Pswp Start={config.PIN_DBM} Stop={config.PIN_DBM} Step={config.PIN_STEP}
HB:HB1 MaxOrder={config.HB_ORDER+1} Freq[1]=RFfreq Order[1]={config.HB_ORDER} StatusLevel=2 FundOversample={config.HB_FUND_OVERSAMPLE} MaxIters=100 \
Restart=no UseAllSS_Freqs=yes SweepVar="RFpower" SweepPlan="Plan_Pswp"
#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0
{source}
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_drain_choke Mode=0 SaveCurrent=yes
Short:L_drain_choke N_drain_choke N_drain Mode=-1
Short:C_out_block N_drain N_load_probe Mode=1
{load}
Short:Iload N_load_tuner Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Noise=no
"""

    def build_harmonic_lp_netlist(self, r_h: float, x_h: float, r_f0: float, x_f0: float,
                                  run_id: str, f0_ghz: Optional[float] = None) -> str:
        """Preserve the fundamental termination while scanning only harmonic 2."""
        return self.build_netlist(r_f0, x_f0, run_id, f0_ghz,
                                  harmonic_overrides={2: complex(r_h, x_h)})

    def simulate_harmonic_point(self, r_h: float, x_h: float, r_f0: float, x_f0: float,
                                idx: int = 0, f0_ghz: Optional[float] = None) -> LoadPullPointResult:
        freq = f0_ghz if f0_ghz is not None else math.sqrt(config.TARGET_BAND[0]*config.TARGET_BAND[1])
        run = f"hlp_{idx}_{r_h:.6f}_{x_h:.6f}_{freq:.6f}"
        text = self.build_harmonic_lp_netlist(r_h, x_h, r_f0, x_f0, run, freq)
        return self._simulate(text, run, r_h, x_h)

    def simulate_point(self, r_load: float, x_load: float, idx: int = 0,
                       f0_ghz: Optional[float] = None) -> LoadPullPointResult:
        freq = f0_ghz if f0_ghz is not None else math.sqrt(config.TARGET_BAND[0]*config.TARGET_BAND[1])
        run = f"lp_{idx}_{r_load:.6f}_{x_load:.6f}_{freq:.6f}"
        return self._simulate(self.build_netlist(r_load, x_load, run, freq), run, r_load, x_load)

    def _simulate(self, text, run, r, x):
        from pathlib import Path
        work = Path(self.work_dir)
        net, dataset = work/(run+'.net'), work/(run+'.ds')
        net.write_text(text, encoding='utf8')
        dataset.unlink(missing_ok=True)
        ensure_license()
        def failure(message):
            (work/(run+'.failure.txt')).write_text(message, encoding='utf8')
            return LoadPullPointResult(r_load=r, x_load=x, success=False,
                                       error_msg=f'{message}; diagnostics: {work/run}')
        try:
            proc = subprocess.run([self.sim_exe, net.name], cwd=work, env=self.env,
                capture_output=True, text=True, encoding='utf8', errors='replace', timeout=60)
            if proc.returncode:
                (work/(run+'.stdout.txt')).write_text(proc.stdout, encoding='utf8')
                (work/(run+'.stderr.txt')).write_text(proc.stderr, encoding='utf8')
            check_solver_license(proc.returncode, proc.stdout, proc.stderr)
            if proc.returncode: return failure(f'hpeesofsim exit={proc.returncode}: '+proc.stdout+proc.stderr)
            if not dataset.is_file(): return failure('ADS did not create dataset')
            dump = subprocess.run([self.dsdump_exe, str(dataset)], cwd=work, env=self.env,
                capture_output=True, text=True, encoding='utf8', errors='replace', timeout=30)
            if dump.returncode: return failure('dsdump failed: '+dump.stdout+dump.stderr)
            result = self._parse_dsdump(dump.stdout, r, x)
            if not result.success:
                (work/(run+'.dump.txt')).write_text(dump.stdout, encoding='utf8')
                return failure(result.error_msg)
            net.unlink(missing_ok=True)
            dataset.unlink(missing_ok=True)
            return result
        except ADSLicenseError:
            raise
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            return failure(str(exc))

    def _parse_dsdump(self, ds_out: str, r_load: float, x_load: float) -> LoadPullPointResult:
        """从 dsdump 的 HB1.HB1.HB vectorset 中提取完整频域复数 V/I 并准确计算非线性指标"""
        lines = ds_out.splitlines()
        var_indices: Dict[str, int] = {}
        num_deps = 0
        in_hb_vset = False

        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith('* Vectorset name:'):
                if '"HB1.HB1.HB"' in line:
                    in_hb_vset = True
                else:
                    in_hb_vset = False

            if in_hb_vset:
                m_ndeps = re.match(r'\*\s*Dependent number of variables:\s*(\d+)', line)
                if m_ndeps:
                    num_deps = int(m_ndeps.group(1))

                m_var = re.match(r'^\s*(\d+):\s+"([^"]+)"', line)
                if m_var:
                    idx = int(m_var.group(1))
                    name = m_var.group(2)
                    var_indices[name] = idx

                if line.startswith('----------'):
                    break
            i += 1

        if not in_hb_vset or num_deps == 0:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg="未在 dsdump 中找到 HB1.HB1.HB vectorset")

        required_vars = ["Vload", "Iload.i", "Vs_high", "Is_high.i", "Vs_low", "Is_low.i", "N_in_probe", "I_input.i"]
        missing = [v for v in required_vars if v not in var_indices]
        if missing:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg=f"缺少变量: {missing}")

        idx_vload = var_indices["Vload"]
        idx_iload = var_indices["Iload.i"]
        idx_vs_high = var_indices["Vs_high"]
        idx_is_high = var_indices["Is_high.i"]
        idx_vs_low = var_indices["Vs_low"]
        idx_is_low = var_indices["Is_low.i"]
        idx_in_probe = var_indices["N_in_probe"]
        idx_i_input = var_indices["I_input.i"]

        pin_values: List[float] = []
        pin_spectral_data: List[Dict[int, List]] = []

        while i < len(lines):
            line = lines[i].strip()
            m_pin = re.match(r'Ivalue\s+\d+:\s+"RFpower"\s*=\s*([0-9.eE+-]+)', line)
            if m_pin:
                pin_val = float(m_pin.group(1))
                pin_values.append(pin_val)

                i += 1
                while i < len(lines) and not re.match(r'^\s*\d+:\s+[0-9.eE+-]+', lines[i]):
                    i += 1

                freq_data: Dict[int, List] = {}
                while i < len(lines):
                    freq_match = re.match(r'^\s*(\d+):\s+([0-9.eE+-]+)', lines[i].strip())
                    if not freq_match:
                        break

                    freq_idx = int(freq_match.group(1))
                    i += 1
                    if i >= len(lines):
                        break
                    mix_val = int(lines[i].strip())
                    i += 1

                    deps = [mix_val]
                    for d in range(num_deps - 1):
                        if i >= len(lines):
                            break
                        cm = re.match(r'\s*\(([^,]+),\s*([^)]+)\)', lines[i].strip())
                        if cm:
                            deps.append(complex(float(cm.group(1)), float(cm.group(2))))
                        else:
                            deps.append(complex(0, 0))
                        i += 1

                    freq_data[freq_idx] = deps
                pin_spectral_data.append(freq_data)
                continue
            i += 1

        if not pin_values:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg="未解析到 Pin 扫描数据")

        FREQ_DC = 0
        FREQ_F0 = 1

        pout_list = []
        pae_list = []
        gain_list = []
        pdc_list = []

        for idx, pin_dbm in enumerate(pin_values):
            fdata = pin_spectral_data[idx]
            if FREQ_DC not in fdata or FREQ_F0 not in fdata:
                pout_list.append(-999.0)
                pae_list.append(0.0)
                gain_list.append(-999.0)
                pdc_list.append(0.0)
                continue

            dc_deps = fdata[FREQ_DC]
            f0_deps = fdata[FREQ_F0]

            vload_f0   = f0_deps[idx_vload]
            iload_f0   = f0_deps[idx_iload]
            vinput_f0  = f0_deps[idx_in_probe]
            iinput_f0  = f0_deps[idx_i_input]

            vs_high_dc = dc_deps[idx_vs_high]
            is_high_dc = dc_deps[idx_is_high]
            vs_low_dc  = dc_deps[idx_vs_low]
            is_low_dc  = dc_deps[idx_is_low]

            pdel_w = 0.5 * (vload_f0 * iload_f0.conjugate()).real
            pdc = (vs_high_dc * is_high_dc.conjugate()).real + (vs_low_dc * is_low_dc.conjugate()).real
            p_in_w = 0.5 * (vinput_f0 * iinput_f0.conjugate()).real

            pdel_dbm = 10.0 * math.log10(pdel_w) + 30.0 if pdel_w > 0 else -999.0
            pae = max(100.0 * (pdel_w - p_in_w) / pdc, 0.0) if pdc > 0 else 0.0
            gain = pdel_dbm - pin_dbm

            pout_list.append(pdel_dbm)
            pae_list.append(pae)
            gain_list.append(gain)
            pdc_list.append(pdc)

        def get_val(pin_target: float, val_list: List[float], default: float = 0.0) -> float:
            c_idx = min(range(len(pin_values)), key=lambda k: abs(pin_values[k] - pin_target))
            return val_list[c_idx] if c_idx < len(val_list) else default

        return LoadPullPointResult(
            r_load=r_load,
            x_load=x_load,
            success=True,
            pin_list=pin_values,
            pout_list=pout_list,
            pae_list=pae_list,
            gain_list=gain_list,
            pdc_list=pdc_list,
            pae_at_anchor_pae=get_val(config.PIN_ANCHOR_PAE, pae_list),
            pout_at_anchor_pae=get_val(config.PIN_ANCHOR_PAE, pout_list),
            gain_at_anchor_pae=get_val(config.PIN_ANCHOR_PAE, gain_list),
            pae_at_anchor_pout=get_val(config.PIN_ANCHOR_POUT, pae_list),
            pout_at_anchor_pout=get_val(config.PIN_ANCHOR_POUT, pout_list),
            pdc_at_anchor_pout=get_val(config.PIN_ANCHOR_POUT, pdc_list),
            max_pae=max(pae_list) if pae_list else 0.0,
            max_pout=max(pout_list) if pout_list else 0.0
        )
