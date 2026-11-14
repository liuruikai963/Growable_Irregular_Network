# -*- coding: utf-8 -*-
"""
stage4_plotter.py —— 阶段四 3D 全波场路联合大信号仿真出版级图件生成与自动化同步
包含:
1. compute_dynamic_curves: 基于最新 S3P 与阶段三输入网表，提取 5 频点大信号功率动态响应曲线族 (Pin: 10~30 dBm)
2. plot_stage4_dynamic_response_4quad: 绘制 IEEE Transactions 顶刊标准动态响应四联图 (Fig. 5):
   (a) Transducer Gain vs. Pout (5频点曲线族)
   (b) PAE vs. Pout (5频点曲线族，含 65% 目标虚线)
   (c) Pout vs. Pin (5频点曲线族，含 40.5 dBm 饱和虚线)
   (d) Dynamic DC Power Pdc vs. Pout (5频点曲线族)
3. plot_filleted_fabrication_layout: 绘制实测倒圆角制造版图
4. sync_stage4_figures_to_paper: 自动同步到 paper_draft 图表库
"""

import os
import sys
import json
import shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as PatchPolygon

# 字体设置
import matplotlib.font_manager as fm
_msyh_path = r"C:\Windows\Fonts\msyh.ttc"
if os.path.exists(_msyh_path):
    fm.fontManager.addfont(_msyh_path)
    matplotlib.rc('font', family='Microsoft YaHei')
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def compute_dynamic_curves(results_dir: str) -> dict:
    """调用 ADS HB 在 5 个黄金频点执行 Pin 10->30 dBm 宽动态范围大信号扫描 (耗时 ~5 秒)"""
    sys.path.insert(0, os.path.abspath(os.path.join(results_dir, "..", "..")))
    sys.path.insert(0, os.path.abspath(os.path.join(results_dir, "..", "..", "core")))
    import config
    from license_manager import ensure_license
    ensure_license(force_check=True)

    from ads_hb_simulator import ADSHBSimulator
    from board_geometry import network_layout, apply_board_fillets
    from pipeline_stage4_em_filleted import board_hb_netlist

    s3p_path = os.path.abspath(os.path.join(results_dir, "Filleted_Stepped_3Port.s3p")).replace("\\", "/")
    ip_path = os.path.abspath(os.path.join(results_dir, "..", "03_joint_evaluation", "best_joint_input_circuit.net"))
    op_path = os.path.abspath(os.path.join(results_dir, "..", "03_joint_evaluation", "best_joint_output_circuit.net"))

    if not os.path.exists(s3p_path) or not os.path.exists(ip_path) or not os.path.exists(op_path):
        raise FileNotFoundError(f"缺少必要网表或 S3P 文件进行动态响应扫描: {s3p_path}, {ip_path}, {op_path}")

    with open(op_path, "r", encoding="utf-8") as f:
        op_net = f.read()
    output = network_layout(op_net, "out", lumped_pads=False)
    board = apply_board_fillets(dict(
        networks=[output],
        polygons=output["polygons"],
        name="Filleted_Stepped_3Port",
        bounds=output["polygons"][0].bounds
    ))

    work_dir = os.path.abspath(os.path.join(results_dir, "..", "..", "work", "v28", "ads_dynamic_sweep"))
    os.makedirs(work_dir, exist_ok=True)

    sim = ADSHBSimulator(
        ads_root=config.ADS_ROOT,
        cgh40_lib_path=config.CGH40_LIB_PATH,
        work_dir=work_dir,
        pin_start=10.0,
        pin_stop=30.0,
        pin_step=1.0,
        clean_temp=False
    )

    curves = {}
    for f in config.target_freqs():
        run_id = f"dyn_sweep_{int(f * 1000)}"
        net, _ = board_hb_netlist(sim, board, s3p_path, ip_path, op_path, f, run_id=run_id)
        res = sim.simulate_netlist(net, run_id=run_id)
        if not res.success or not res.pae_percent:
            raise RuntimeError(f"频点 {f:.2f} GHz 动态功率扫描失败: {res.error_msg}")
        curves[float(f)] = {
            "pin": [round(float(x), 2) for x in res.pin_dbm],
            "pout": [round(float(x), 2) for x in res.pout_dbm],
            "gain": [round(float(x), 2) for x in res.gain_db],
            "pae": [round(float(x), 2) for x in res.pae_percent],
            "pdc": [round(float(x), 2) for x in res.pdc_w]
        }

    curves_cache = os.path.join(results_dir, "em_dynamic_curves.json")
    with open(curves_cache, "w", encoding="utf-8") as f:
        json.dump(curves, f, indent=2)

    return curves


def generate_stage4_plots(results_dir: str, curves: dict = None):
    """根据 results_dir 自动生成最新出版级图件 (包含标准 5 频点功率动态扫描曲线族)"""
    summary_path = os.path.join(results_dir, "em_filleted_summary.json")
    geo_path = os.path.join(results_dir, "board_geometry.json")
    curves_cache = os.path.join(results_dir, "em_dynamic_curves.json")

    # 1. 动态曲线提取
    if curves is None:
        if os.path.exists(curves_cache):
            with open(curves_cache, "r", encoding="utf-8") as f:
                raw_curves = json.load(f)
                curves = {float(k): v for k, v in raw_curves.items()}
        else:
            curves = compute_dynamic_curves(results_dir)

    # 2. 绘制 IEEE 顶刊标准四联动态响应图 (Fig. 5)
    quad_png = os.path.join(results_dir, "stage4_hb_dynamic_response_4quad.png")
    quad_pdf = os.path.join(results_dir, "stage4_hb_dynamic_response_4quad.pdf")
    plot_stage4_dynamic_response_4quad(curves, quad_png, quad_pdf)

    # 3. 绘制实测倒圆角版图
    if os.path.exists(geo_path):
        with open(geo_path, "r", encoding="utf-8") as f:
            geo_data = json.load(f)
        layout_png = os.path.join(results_dir, "filleted_fabrication_layout.png")
        plot_filleted_fabrication_layout(geo_data, layout_png)

    # 4. 同步到论文目录
    sync_stage4_figures_to_paper(results_dir)


def plot_stage4_dynamic_response_4quad(
    curves: dict,
    out_png: str,
    out_pdf: str = None,
    target_pae: float = 65.0,
    target_pout: float = 40.5
):
    """
    绘制 IEEE Transactions 顶刊标准 300 DPI 阶段四全波大信号动态响应四联图 (Fig. 5):
    (a) 功率增益压缩特性曲线 (Transducer Gain vs. Pout)
    (b) 功率附加效率响应曲线 (PAE vs. Pout, 标绘 65% 设计目标线)
    (c) 大信号饱和功率传输特性 (Pout vs. Pin, 标绘 40.5 dBm 饱和线与线性参考)
    (d) 直流动态功耗曲线 (Pdc vs. Pout)
    """
    if not curves:
        return

    # IEEE Transactions 典雅工科配色
    colors = ['#1A365D', '#0D9488', '#D97706', '#E11D48', '#7C3AED']
    markers = ['o', 's', '^', 'D', 'v']

    fig, axes = plt.subplots(2, 2, figsize=(10.5, 8.5), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')

    sorted_freqs = sorted(curves.keys())

    ax_a = axes[0, 0]
    ax_b = axes[0, 1]
    ax_c = axes[1, 0]
    ax_d = axes[1, 1]

    for idx, f_ghz in enumerate(sorted_freqs):
        c = colors[idx % len(colors)]
        m = markers[idx % len(markers)]
        data = curves[f_ghz]
        pin = data["pin"]
        pout = data["pout"]
        gain = data["gain"]
        pae = data["pae"]
        pdc = data["pdc"]
        lbl = f"{f_ghz:.2f} GHz"

        ax_a.plot(pout, gain, color=c, marker=m, markersize=4.2, lw=1.6, label=lbl, alpha=0.92)
        ax_b.plot(pout, pae, color=c, marker=m, markersize=4.2, lw=1.6, label=lbl, alpha=0.92)
        ax_c.plot(pin, pout, color=c, marker=m, markersize=4.2, lw=1.6, label=lbl, alpha=0.92)
        ax_d.plot(pout, pdc, color=c, marker=m, markersize=4.2, lw=1.6, label=lbl, alpha=0.92)

    # Subplot (a): Gain vs Pout
    ax_a.set_xlabel("Output Power $P_{\\mathrm{out}}$ (dBm)", fontsize=10.5, fontweight='bold')
    ax_a.set_ylabel("Power Gain (dB)", fontsize=10.5, fontweight='bold')
    ax_a.set_title("(a) Transducer Power Gain vs. $P_{\\mathrm{out}}$", fontsize=11, fontweight='bold', pad=8)
    ax_a.grid(True, linestyle=':', alpha=0.6)
    ax_a.legend(loc='lower left', fontsize=8.5, framealpha=0.92)

    # Subplot (b): PAE vs Pout
    ax_b.set_xlabel("Output Power $P_{\\mathrm{out}}$ (dBm)", fontsize=10.5, fontweight='bold')
    ax_b.set_ylabel("Power-Added Efficiency (%)", fontsize=10.5, fontweight='bold')
    ax_b.set_title("(b) PAE vs. $P_{\\mathrm{out}}$", fontsize=11, fontweight='bold', pad=8)
    ax_b.axhline(target_pae, color='#DC2626', linestyle='--', lw=1.2, label=f'Target PAE ({target_pae:.0f}%)')
    ax_b.grid(True, linestyle=':', alpha=0.6)
    ax_b.legend(loc='upper left', fontsize=8.5, framealpha=0.92)

    # Subplot (c): Pout vs Pin
    ax_c.set_xlabel("Available Input Power $P_{\\mathrm{in}}$ (dBm)", fontsize=10.5, fontweight='bold')
    ax_c.set_ylabel("Output Power $P_{\\mathrm{out}}$ (dBm)", fontsize=10.5, fontweight='bold')
    ax_c.set_title("(c) Output Power $P_{\\mathrm{out}}$ vs. $P_{\\mathrm{in}}$", fontsize=11, fontweight='bold', pad=8)
    ax_c.axhline(target_pout, color='#2563EB', linestyle='--', lw=1.2, label=f'Saturation Threshold ({target_pout:.1f} dBm)')
    ax_c.grid(True, linestyle=':', alpha=0.6)
    ax_c.legend(loc='lower right', fontsize=8.5, framealpha=0.92)

    # Subplot (d): Pdc vs Pout
    ax_d.set_xlabel("Output Power $P_{\\mathrm{out}}$ (dBm)", fontsize=10.5, fontweight='bold')
    ax_d.set_ylabel("Dynamic DC Power $P_{\\mathrm{dc}}$ (W)", fontsize=10.5, fontweight='bold')
    ax_d.set_title("(d) Dynamic DC Power $P_{\\mathrm{dc}}$ vs. $P_{\\mathrm{out}}$", fontsize=11, fontweight='bold', pad=8)
    ax_d.grid(True, linestyle=':', alpha=0.6)
    ax_d.legend(loc='upper left', fontsize=8.5, framealpha=0.92)

    plt.tight_layout(pad=2.2)
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    plt.savefig(out_png, dpi=300)
    if out_pdf:
        plt.savefig(out_pdf)
    plt.close()
    print(f"[阶段四出图] IEEE 顶刊标准动态响应四联图已生成: {out_png}")


def plot_filleted_fabrication_layout(geo_data: dict, out_png: str):
    fig, ax = plt.subplots(figsize=(10.0, 6.5), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')

    # 绘制多边形
    for idx, poly_pts in enumerate(geo_data.get("polygons", [])):
        pts = np.array(poly_pts)
        patch = PatchPolygon(pts, closed=True, facecolor='#E2B774', edgecolor='#78350F', lw=1.2, zorder=2)
        ax.add_patch(patch)

    # 绘制端口
    ports = geo_data.get("ports", [])
    port_colors = {'P1': '#DC2626', 'P2': '#2563EB', 'P3': '#059669'}
    for idx, p in enumerate(ports):
        px, py = p["x"], p["y"]
        axis = p.get("axis", "X")
        pname = f"P{idx+1}"
        color = port_colors.get(pname, '#DC2626')
        ax.plot(px, py, marker='o', markersize=8, color=color, zorder=5)
        offset_x = 0.8 if axis == 'X' else 0.0
        offset_y = 0.8 if axis == 'Y' else 0.0
        ax.text(px + offset_x, py + offset_y, f"{pname} ({p.get('role', '')})",
                fontsize=9.5, fontweight='bold', color=color, zorder=6)

    # 边界设置
    bounds = geo_data.get("bounds", [0, 0, 50, 20])
    margin = geo_data.get("margin", 5.0)
    ax.set_xlim(bounds[0] - margin, bounds[2] + margin)
    ax.set_ylim(bounds[1] - margin, bounds[3] + margin)
    ax.set_aspect('equal', adjustable='box')
    ax.set_xlabel("Dimension X (mm)", fontsize=10.5, fontweight='bold')
    ax.set_ylabel("Dimension Y (mm)", fontsize=10.5, fontweight='bold')
    ax.set_title("Filleted 3-Port Physical Fabrication Layout (HFSS 3D Model View)", fontsize=12, fontweight='bold', pad=10)
    ax.grid(True, linestyle=':', alpha=0.5)

    plt.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    plt.savefig(out_png, dpi=300)
    plt.close()
    print(f"[阶段四出图] 物理倒圆角版图已生成: {out_png}")


def sync_stage4_figures_to_paper(results_dir: str):
    quad_png = os.path.join(results_dir, "stage4_hb_dynamic_response_4quad.png")
    quad_pdf = os.path.join(results_dir, "stage4_hb_dynamic_response_4quad.pdf")
    layout_png = os.path.join(results_dir, "filleted_fabrication_layout.png")
    if not os.path.exists(quad_png):
        return

    project_root = os.path.abspath(os.path.join(results_dir, "..", "..", ".."))
    dest_dirs = [
        os.path.join(project_root, "paper_draft", "figures"),
        os.path.join(project_root, "paper_draft", "zh", "figures")
    ]
    for d in dest_dirs:
        if os.path.exists(d):
            # 同步 4Quad 命名
            shutil.copy2(quad_png, os.path.join(d, "Fig05_HB_Dynamic_Response_4Quad.png"))
            if os.path.exists(quad_pdf):
                shutil.copy2(quad_pdf, os.path.join(d, "Fig05_HB_Dynamic_Response_4Quad.pdf"))
            # 同步 2x2 命名 (兼容老手稿引用)
            shutil.copy2(quad_png, os.path.join(d, "Fig05_HB_Dynamic_Response_2x2.png"))
            if os.path.exists(quad_pdf):
                shutil.copy2(quad_pdf, os.path.join(d, "Fig05_HB_Dynamic_Response_2x2.pdf"))
            # 同步版图
            if os.path.exists(layout_png):
                shutil.copy2(layout_png, os.path.join(d, "Fig03_Filleted_Layout.png"))
            print(f"[阶段四同步] 图件已自动全量同步至论文图库: {d}")


if __name__ == '__main__':
    res_dir = r"D:\study\research\project\HFSS\Growable_Irregular_Network\My_Optimizer\results\04_em_filleted_validation"
    generate_stage4_plots(res_dir)
