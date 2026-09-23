# -*- coding: utf-8 -*-
"""
extract_gate_input_z.py —— 阶段二负载锚接口: 真实栅极看入复阻抗的"读取/占位"层

物理依据 (Source-pull): 输入匹配网络要共轭匹配的负载, 是"固定漏极输出网络 + 偏置下、
管芯从栅极看入的输入阻抗 Z_gate(f)"。传统 Source-pull 在固定输出负载下扫源阻抗,
其最优源反射即 Z_gate 的共轭。因此阶段二输入评估器的 P2 栅口参考阻抗, 应锚定
"真实输出网络加载下的 Z_gate", 而非固定 200Ω 近似。

重要 (学术诚实): 本项目不编造 Z_gate 数值。型号级输入阻抗须由"漏接真实输出网络 +
管芯 HB 小信号探针"实测提取 (后续在 ads_hb_simulator 新增 gate-pull HB 探针网表填实)。
本接口负责统一读写这一锚定值来源, 使演化 / 评估 / 报告全过程引用一致:
  - 若 gate_input_z.json 存在 → 读真值作为 P2 栅口参考阻抗(复数);
  - 若不存在 → 维持 config 的固有默认(200Ω 高阻近似), 并在报告中明确标注"占位,
    待 HB 栅极探针实测填实", 绝不冒充实测数据。
"""

import os
import sys
import json
from typing import Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

DEFAULT_GATE_Z_JSON = os.path.join(CURRENT_DIR, "results", "input_network", "gate_input_z.json")


def load_gate_z_anchor(json_path: Optional[str] = None) -> Tuple[Optional[complex], str]:
    """
    读取栅极看入阻抗锚定值。返回 (z_gate_or_None, source_desc)。
    source_desc 用于评估/报告中标注该阻抗来源 (实测 / 占位)。
    """
    path = json_path or DEFAULT_GATE_Z_JSON
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            zg = data.get("z_gate_center_complex")
            if zg and "re" in zg and "im" in zg:
                z = complex(float(zg["re"]), float(zg["im"]))
                method = data.get("method", "unknown")
                return z, f"实测锚定(Z_gate≈{z.real:.1f}{z.imag:+.1f}j Ω, {method})"
        except Exception:
            pass
    return None, "占位(未提供HB栅极探针实测, 维持200Ω高阻近似, 待填实, 非实测)"


if __name__ == '__main__':
    z, desc = load_gate_z_anchor()
    print(f"[阶段二负载锚] Z_gate = {z} | 来源: {desc}")