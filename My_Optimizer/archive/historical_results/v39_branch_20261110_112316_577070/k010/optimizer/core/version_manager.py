# -*- coding: utf-8 -*-
"""
version_manager.py —— 版本号推演、精确时间戳与原子化覆盖管理模块
遵循《工作留痕与工作日志自动化铁律》与《文件系统纯洁性准则》:
1. 目录结构绝对干净: 永远就地覆盖 (In-place Overwrite) 目标文件，绝不在磁盘累积多余文件夹或带版本号的散乱文件；
2. 科研留痕绝对清晰: 在网表头部、JSON 元数据、评测报告及结构图标题中完整内嵌精确版本号与时间戳。
"""

import os
import re
import json
from datetime import datetime
from typing import Tuple, Optional, Dict, Any


def result_fingerprint(netlists):
    """Fingerprint source code, operating conditions, targets and exact network files."""
    import hashlib
    from pathlib import Path
    import config
    root=Path(__file__).resolve().parents[1]
    files=list((root/'core').glob('*.py'))+list(root.glob('pipeline*.py'))+[root/'config.py']
    files+=[root/'core/broadband_zopt_trajectory.json']
    if any('input' in Path(p).name for p in netlists): files.append(root/'core/broadband_gate_z_trajectory.json')
    files+=list((root/'load_pull').glob('*.py'))+list((root/'common').glob('*.py'))
    files.append(Path(config.CGH40_LIB_PATH))
    source=hashlib.sha256()
    for path in sorted(files):
        source.update(str(path.relative_to(root) if path.is_relative_to(root) else path).encode());source.update(path.read_bytes())
    return dict(schema=2,source_sha256=source.hexdigest(),freqs_ghz=list(config.target_freqs()),
        pin_dbm=config.PIN_DBM,vds=config.VDS_VOLTAGE,vgs=config.VGS_VOLTAGE,
        branch_harmonic_k=float(os.environ.get('MY_OPT_BRANCH_HARMONIC_K', str(config.HARMONIC_OBJECTIVE_WEIGHT / 10.0))),
        min_gain_db=config.MIN_GAIN_REQUIRED_DB,cma_pae_averaging=config.CMA_PAE_AVERAGING,
        netlists={str(Path(p).resolve()):hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in netlists})


def finish_result(summary,networks,goals):
    """Completion is independent of performance; invalid solver/geometry never completes."""
    from pathlib import Path
    from board_geometry import network_layout
    import hashlib
    geometries={}
    for role,path in networks:
        layout=network_layout(Path(path).read_text(encoding='utf8'),role)
        geometries[role]=hashlib.sha256(b''.join(p.wkb for p in layout['polygons'])).hexdigest()
    checks=[]
    for name,value,operator,threshold,kind in goals:
        if not isinstance(value,(int,float)) or not __import__('math').isfinite(value):
            raise ValueError(f'{name}: 非有限指标')
        passed=value<=threshold if operator=='<=' else value>=threshold
        checks.append(dict(metric=name,value=value,operator=operator,threshold=threshold,passed=passed,kind=kind))
    summary.update(geometry_sha256=geometries,state='DONE',execution_complete=True,solver_valid=True,geometry_valid=True,
        performance_pass=all(c['passed'] for c in checks),acceptance=checks,
        unmet_requirements=[c['metric'] for c in checks if not c['passed']],
        provenance=result_fingerprint([p for _,p in networks]),
        averaging='trapezoidal_integral_over_frequency_span',
        power_reference=dict(pae='net_RF_power_accepted_at_PA_input',gain='Pout_minus_available_Pin',
            drive='fixed_available_input_power; no_saturation_or_optimal_drive_claim'))
    return summary


def reusable_result(summary):
    """Reject legacy/stale summaries, including changed upstream networks and code."""
    p=summary.get('provenance',{})
    try:
        return (summary.get('state')=='DONE' and summary.get('solver_valid') is True
            and summary.get('geometry_valid') is True and bool(p.get('netlists'))
            and p==result_fingerprint(p['netlists']))
    except (OSError,ValueError):
        return False

_CN_DIGITS = "零一二三四五六七八九"


def int_to_cn_version(num: int) -> str:
    """将数字版本转为中文展示标签，例如 19 -> '版本十九', 20 -> '版本二十'"""
    if num <= 0:
        return f"版本{num}"
    if num < 10:
        return f"版本{_CN_DIGITS[num]}"
    elif num == 10:
        return "版本十"
    elif num < 20:
        return f"版本十{_CN_DIGITS[num % 10]}"
    else:
        tens = num // 10
        rem = num % 10
        rem_str = _CN_DIGITS[rem] if rem > 0 else ""
        return f"版本{_CN_DIGITS[tens]}十{rem_str}"


def version_label(version_str: str) -> str:
    """将 'v19' / 'V20' 转为 '版本十九' / '版本二十'，无法识别则返回原字符串"""
    if not version_str:
        return "最新版"
    m = re.fullmatch(r"[vV]?(\d+)", version_str.strip())
    if m:
        return int_to_cn_version(int(m.group(1)))
    return version_str


def resolve_version_and_timestamp(
    summary_path: str,
    explicit_version: Optional[str] = None,
    default_start_version: str = "v19",
    auto_increment: bool = False
) -> Tuple[str, str, str]:
    """
    自动推演或确认当前运行的版本号、中文标签与精确时间戳。

    - 若 explicit_version 给定（例如命令行传入 --version v19），则直接采用该版本号；
    - 若未指定，则读取既有 summary_path 中的当前版本：
        - 若 auto_increment=True，则递增；
        - 若 auto_increment=False（默认），则保持当前版本（视为内部演进迭代，严禁擅自跳版本）；
    - 时间戳统一生成当前精确到秒的字符串 (YYYY-MM-DD HH:MM:SS)。

    返回: (version_str, version_lbl, timestamp_str)
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if explicit_version:
        v_clean = explicit_version.strip()
        if not v_clean.lower().startswith('v') and v_clean.isdigit():
            v_clean = f"v{v_clean}"
        return v_clean, version_label(v_clean), now_str

    # 尝试从既有 summary 文件中读取当前版本
    if os.path.exists(summary_path):
        try:
            with open(summary_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            prev_v = data.get("version") or data.get("run_id", "")
            m = re.fullmatch(r"[vV]?(\d+)", str(prev_v).strip())
            if m:
                cur_num = int(m.group(1))
                target_num = cur_num + 1 if auto_increment else cur_num
                target_v = f"v{target_num}"
                return target_v, version_label(target_v), now_str
        except Exception:
            pass

    return default_start_version, version_label(default_start_version), now_str


def inject_netlist_header(
    netlist_code: str,
    circuit_title: str,
    version: str,
    version_lbl: str,
    timestamp: str,
    extra_meta: Optional[Dict[str, Any]] = None
) -> str:
    """
    在网表头部注入规范的版本号、时间戳与工程元数据注释。
    """
    lines = [
        "; ===========================================================================",
        f"; Circuit: {circuit_title}",
        f"; Version: {version} ({version_lbl})",
        f"; Timestamp: {timestamp}",
        "; Optimization: Autonomous Growth & Directed Synthesis",
        "; Substrate: Rogers RO4350B (H=0.762mm, Er=3.66, Mur=1.0)",
    ]
    if extra_meta:
        for k, v in extra_meta.items():
            lines.append(f"; {k}: {v}")
    lines.append("; ===========================================================================")
    lines.append("")

    # 如果网表原本已经有旧头部注释，可以平滑替换或置顶
    clean_body = netlist_code.lstrip()
    return "\n".join(lines) + clean_body


def atomic_write_json(filepath: str, data: Dict[str, Any]):
    """
    就地原子化覆盖写入 JSON 数据，保障文件一致性。
    """
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    temp_path = f"{filepath}.tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    # 原子替换
    if os.path.exists(filepath):
        os.replace(temp_path, filepath)
    else:
        os.rename(temp_path, filepath)
