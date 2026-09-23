# -*- coding: utf-8 -*-
"""
run_input_broadband_mvp.py —— 受控 MVP: "单节 vs 多节阶梯输入网"宽带驱动能力实证

背景 (版本十一 M2 队列, 柳锐凯授权"先按思路试一下,不行就算了"):
  当前阶段三基线 (results/dual_network_joint/joint_eval_report.txt) 显示——
    1.8 GHz: PAE 57.84% / Pout 41.52 dBm / 增益 8.52 dB   (驱动充足)
    2.7 GHz: PAE 40.52% / Pout 38.25 dBm / 增益 5.25 dB   (欠驱动)
    3.6 GHz: PAE 40.67% / Pout 37.11 dBm / 增益 4.11 dB   (严重欠驱动)
 根因假设: 当前真实输入网 best_input_network.net 主匹配仅**单节**微带
 (TL_main W=0.40/L=14.19mm, 约 λ/4 单谐振), 是窄带变换器——只能在一个频点
 附近喂饱驱动, 高/低边缘驱动崩塌。宽带驱动需**多节阶梯级联**(切比雪夫/多节
 阻抗变换中"多节=宽带"的经典直觉)。

MVP 目标: 在**输出网络完全不动(冻结)**的同一真实双网三频点 HB 平台上, 仅把
输入主匹配从单节替换为 2/3/4 节阶梯, 看能否显著拉起 2.7/3.6GHz 的 PAE/Pout。
是 → 则"多节宽带输入"方向成立, 转入正式输入演化(以真实双网 PAE 为目标);
否 → 判该方向失效, 放弃。

学术诚实: 本脚本只做"结构改型对照", 不声称任何数值为实测最优; 所有结果来自
同一 ADS 大信号 HB 引擎, 输出网络固定, 唯一变量为输入主匹配段数/几何。

产出: results/input_broadband_mvp/ 下逐候选报告 + 汇总对照表。
"""

import os
import sys
import json
from datetime import datetime
from typing import List, Dict

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from ads_hb_simulator import ADSHBSimulator, HBSimulationResult
from license_manager import ensure_license

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass

RESULTS_DIR = os.path.join(CURRENT_DIR, "results", "input_broadband_mvp")
OUTPUT_NET = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "best_3port_circuit.net")
BASELINE_NET = os.path.join(CURRENT_DIR, "results", "input_network", "best_input_network.net")
FREQS = (1.8, 2.7, 3.6)

# 候选输入网: 每项为 {name, sections:[(W_mm, L_mm), ...], bias:(W,L)}
#   sections = 主匹配串联阶梯段 (源口 N_P1 -> 栅口 N_P2 逐段级联)
#   bias     = 栅偏置 λ/4 高阻支节 (栅口 -> 地, 供 VGS + 谐波终端)
#   基线 S1 即取自既有 best_input_network.net 的单节结构, 作为等口径对照组。
CANDIDATES: List[Dict] = [
    {"name": "S1_single_baseline", "sections": [(0.40, 14.186)], "bias": (0.622, 14.415)},
    {"name": "M2_staggered",       "sections": [(0.60, 9.0), (0.40, 8.0)], "bias": (0.622, 14.415)},
    {"name": "M3_staggered",       "sections": [(0.70, 7.0), (0.55, 6.5), (0.40, 6.0)], "bias": (0.622, 14.415)},
    {"name": "M3_long",            "sections": [(0.65, 9.5), (0.50, 8.5), (0.38, 7.5)], "bias": (0.622, 14.415)},
    {"name": "M4_quad",            "sections": [(0.72, 6.0), (0.60, 5.5), (0.48, 5.0), (0.38, 5.0)], "bias": (0.622, 14.415)},
]


def build_input_net(sections, bias) -> str:
    """生成输入二端口 .net (Port + MLIN 行), 复用双网合体节点映射
    N_P1→源(N_in_mat), N_P2→栅(N_gate), '0'→栅偏置馈电点(N_gbias_far)"""
    n_main = len(sections)
    lines = [
        "; ===========================================================",
        "; ADS Netlist — 输入二端口网络 (多节阶梯主匹配 + 栅偏置 λ/4) [MVP]",
        "; ===========================================================",
        "",
        "; --- 1. 微带基板定义 (MSUB) ---",
        "model MSub1 MSUB H=0.762 mm Er=3.66 Mur=1 Cond=58130000.0 T=0.035 mm TanD=0.0037 Rough=0.0 mm",
        "",
        "; --- 2. 端口定义 (Port) ---",
        "Port:P1 N_P1 0 Num=1 Z=50.0000",
        "Port:P2 N_P2 0 Num=2 Z=50.0000",
        "",
        "; --- 3. 主匹配阶梯 + 栅偏置 (MLIN) ---",
    ]
    # 源口 N_P1 作为首段起点; 中间节点用 MLIN:TL_main{i} 首尾相接
    prev_node = "N_P1"
    for i, (w, l) in enumerate(sections, start=1):
        name = f"TL_main{i}" if n_main > 1 else "TL_main"
        next_node = "N_P2" if i == n_main else f"N_i{i}"
        lines.append(f"MLIN:{name} {prev_node} {next_node} W={w:.3f} mm L={l:.3f} mm Subst=\"MSub1\"")
        prev_node = next_node if i != n_main else prev_node
    # 栅偏置 λ/4 高阻支节: 栅口 P2 -> 地
    bw, bl = bias
    lines.append(f"MLIN:TL_bias N_P2 0 W={bw:.3f} mm L={bl:.3f} mm Subst=\"MSub1\"")
    lines += [
        "",
        "; --- 4. 仿真控制器 (仅占位, 双网合体以 HB 为准) ---",
        "SweepPlan:Plan1 Start=1.8 GHz Stop=4.0 GHz Step=0.05 GHz",
        "S_Param:SP1 SweepPlan=\"Plan1\"",
    ]
    return "\n".join(lines)


def eval_single(hb, input_net_path, label) -> List[Dict]:
    """对单个输入网做双网合体三频点 HB, 返回逐频结果"""
    out = []
    for f in FREQS:
        run_id = f"mvp_{label}_f{f:g}".replace(".", "_")
        try:
            net = hb.build_dual_network_hb_netlist(input_net_path, OUTPUT_NET, run_id=run_id, rf_freq_ghz=f)
            res = hb.simulate_netlist(net, run_id=run_id)
        except Exception as e:
            res = HBSimulationResult(success=False, error_msg=str(e))
        out.append({
            "freq_ghz": f,
            "success": res.success,
            "pae": getattr(res, 'pae_at_33', 0.0),
            "pout": getattr(res, 'pout_at_33', 0.0),
            "pdc": getattr(res, 'pdc_at_33', 0.0),
            "gain": getattr(res, 'gain_at_33', getattr(res, 'pout_at_33', 0.0) - 33.0),
            "err": "" if res.success else res.error_msg[:60],
        })
    return out


def main():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    print("=" * 86)
    print("  受控 MVP: 单节 vs 多节阶梯输入网 —— 宽带驱动能力对照 (输出网络冻结)")
    print("  输出网表冻结:", OUTPUT_NET)
    print(f"  三频点: {FREQS} GHz | Pin=33 dBm | 唯一变量 = 输入主匹配段数/几何")
    print("=" * 86, flush=True)

    if not os.path.exists(OUTPUT_NET):
        print(f"[FATAL] 输出网表缺失: {OUTPUT_NET}")
        return

    ensure_license()
    hb = ADSHBSimulator(
        rf_freq_ghz=2.7, vds=28.0, vgs=-2.7,
        pin_start=33.0, pin_stop=33.0, pin_step=1.0, hb_order=5, clean_temp=True,
    )

    # 保存探针网表, 供 hb.build_dual_network_hb_netlist 读取元件行
    probe_paths: Dict[str, str] = {}
    for cand in CANDIDATES:
        net_text = build_input_net(cand["sections"], cand["bias"])
        base = cand["name"]
        # 仅当输入网与基线物理等价时复用既有 best_input_network.net; 其余写新探针网表
        if base == "S1_single_baseline":
            probe_path = BASELINE_NET if os.path.exists(BASELINE_NET) else os.path.join(RESULTS_DIR, base + ".net")
            if not os.path.exists(BASELINE_NET):
                with open(probe_path, "w", encoding="utf-8") as f:
                    f.write(net_text)
        else:
            probe_path = os.path.join(RESULTS_DIR, base + ".net")
            with open(probe_path, "w", encoding="utf-8") as f:
                f.write(net_text)
        probe_paths[base] = probe_path
        print(f"  [{base}] 写入探针网表: {probe_path}", flush=True)

    rows = []
    for cand in CANDIDATES:
        label = cand["name"]
        nsec = len(cand["sections"])
        print(f"\n------ 评估候选 [{label}] (主匹配段数={nsec}) ------", flush=True)
        results = eval_single(hb, probe_paths[label], label)
        valid = [r for r in results if r["success"]]
        min_pae = min((r["pae"] for r in valid), default=0.0)
        avg_pae = sum((r["pae"] for r in valid), 0.0) / len(valid) if valid else 0.0
        min_pout = min((r["pout"] for r in valid), default=0.0)
        for r in results:
            mark = "OK" if r["success"] else "FAIL"
            print(f"    {r['freq_ghz']:.2f} GHz | PAE={r['pae']:6.2f}% | Pout={r['pout']:6.2f}dBm | "
                  f"Pdc={r['pdc']:5.2f}W | 增益={r['gain']:5.2f}dB | {mark}"
                  + (f" | {r['err']}" if not r['success'] else ""), flush=True)
        rows.append({
            "candidate": label, "n_sections": nsec,
            "freqs": results,
            "min_pae": round(min_pae, 3), "avg_pae": round(avg_pae, 3),
            "min_pout_dbm": round(min_pout, 3),
        })

    # 汇总对照表
    print("\n" + "=" * 86)
    print("  MVP 汇总对照 (同一真实双网 HB, 输出冻结, 仅输入段数/几何不同)")
    print("  " + "-" * 82)
    print(f"  {'候选':<22}{'段数':<5}{'minPAE%':<10}{'avgPAE%':<10}{'minPout':<10}{'1.8G PAE':<10}{'2.7G PAE':<10}{'3.6G PAE':<10}")
    for r in rows:
        by_f = {x["freq_ghz"]: x for x in r["freqs"]}
        print(f"  {r['candidate']:<22}{r['n_sections']:<6}{r['min_pae']:<10}{r['avg_pae']:<10}"
              f"{r['min_pout_dbm']:<11}{by_f[1.8]['pae']:<10.2f}{by_f[2.7]['pae']:<10.2f}{by_f[3.6]['pae']:<10.2f}")
    print("=" * 86)

    out_json = {
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "output_net_frozen": OUTPUT_NET,
        "freqs_ghz": list(FREQS),
        "baseline_name": CANDIDATES[0]["name"],
        "rows": rows,
    }
    with open(os.path.join(RESULTS_DIR, "mvp_summary.json"), "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=1)
    print(f"\n已保存: {os.path.join(RESULTS_DIR, 'mvp_summary.json')}")


if __name__ == '__main__':
    main()