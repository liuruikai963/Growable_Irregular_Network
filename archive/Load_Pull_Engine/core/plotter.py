# -*- coding: utf-8 -*-
"""
Load-Pull Plotter
绘制顶刊标准阻抗平面等高线圆图 (Cartesian Contour Map) 与史密斯圆图等高线 (Smith Chart Contour Map)
"""
import os
import math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle

import config

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def plot_loadpull_cartesian_contour(analysis_dict: dict, save_path: str):
    """绘制阻抗直角坐标系等高线图 (R-X 平面)"""
    X = analysis_dict["grid_X"]
    Y = analysis_dict["grid_Y"]
    Z_pae = analysis_dict["grid_PAE"]
    Z_pout = analysis_dict["grid_Pout"]
    
    z_pae = analysis_dict["z_opt_pae"]
    z_pout = analysis_dict["z_opt_pout"]
    z_trade = analysis_dict["z_tradeoff"]
    z_ref = config.Z_TARGET_REF

    fig, ax = plt.subplots(figsize=(11, 8.5), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_facecolor('#F8F9FA')

    # 1. 绘制 PAE 彩色填色等高线
    pae_levels = np.arange(55.0, 76.0, 2.0)
    cf = ax.contourf(X, Y, Z_pae, levels=pae_levels, cmap='YlGnBu', alpha=0.85)
    cbar = fig.colorbar(cf, ax=ax, pad=0.03, aspect=25)
    cbar.set_label(f'PAE (%) @ Pin = {config.PIN_ANCHOR_PAE:.0f} dBm', fontsize=11, fontweight='bold')

    # 2. 绘制 PAE 等高线线条与标注
    cs_pae = ax.contour(X, Y, Z_pae, levels=pae_levels, colors='#1B4F72', linewidths=1.2)
    ax.clabel(cs_pae, inline=True, fontsize=9, fmt='%.0f%%')

    # 3. 绘制 Pout 等高线线条 (红色虚线)
    pout_levels = np.arange(40.5, 43.5, 0.5)
    cs_pout = ax.contour(X, Y, Z_pout, levels=pout_levels, colors='#C0392B', linestyles='--', linewidths=1.5)
    ax.clabel(cs_pout, inline=True, fontsize=9, fmt='%.1f dBm')

    # 4. 标注核心极值点
    ax.plot(z_pae.real, z_pae.imag, 'o', color='#27AE60', markersize=10, markeredgecolor='black', markeredgewidth=1.5,
            label=f'最佳效率阻抗 Z_opt(PAE): ({z_pae.real:.1f} + j{z_pae.imag:.1f}) Ω')
    
    ax.plot(z_pout.real, z_pout.imag, 's', color='#E74C3C', markersize=10, markeredgecolor='black', markeredgewidth=1.5,
            label=f'最大功率阻抗 Z_opt(Pout): ({z_pout.real:.1f} + j{z_pout.imag:.1f}) Ω')
    
    ax.plot(z_trade.real, z_trade.imag, '*', color='#F39C12', markersize=14, markeredgecolor='black', markeredgewidth=1.5,
            label=f'帕累托折中阻抗 Z_tradeoff: ({z_trade.real:.1f} + j{z_trade.imag:.1f}) Ω')

    ax.plot(z_ref.real, z_ref.imag, '^', color='#8E44AD', markersize=11, markeredgecolor='black', markeredgewidth=1.5,
            label=f'历史对标参考值 Z_ref: ({z_ref.real:.2f} + j{z_ref.imag:.2f}) Ω')

    ax.set_title(f"CGH40010F GaN PA (2.4 GHz) —— 负载阻抗牵引等高线云图 (Load-Pull Contours)\n"
                 f"实线: PAE (%) @ Pin={config.PIN_ANCHOR_PAE:.0f} dBm | 虚线: Pout (dBm) @ Pin={config.PIN_ANCHOR_POUT:.0f} dBm",
                 fontsize=13, fontweight='bold', pad=12)
    ax.set_xlabel("负载阻抗实部 Re(ZL) (Ω)", fontsize=11, fontweight='bold')
    ax.set_ylabel("负载阻抗虚部 Im(ZL) (Ω)", fontsize=11, fontweight='bold')
    ax.grid(True, linestyle=':', alpha=0.6)
    ax.legend(loc='lower right', framealpha=0.95, fontsize=10)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    plt.close()


def plot_loadpull_smith_contour(analysis_dict: dict, save_path: str):
    """绘制史密斯圆图等高线 (Smith Chart)"""
    fig, ax = plt.subplots(figsize=(10, 10), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_facecolor('#FAFAFA')

    # 绘制基础 Smith Chart 边界圆 (单位圆)
    unit_circle = Circle((0, 0), 1.0, edgecolor='#2C3E50', facecolor='#FDFEFE', linewidth=1.8)
    ax.add_patch(unit_circle)

    # 绘制典型等电阻圆 (r = R/50)
    for r in [0.2, 0.5, 1.0, 2.0]:
        cx = r / (1.0 + r)
        rad = 1.0 / (1.0 + r)
        ax.add_patch(Circle((cx, 0), rad, edgecolor='#BDC3C7', facecolor='none', linestyle='--', linewidth=0.8))

    # 绘制中心轴
    ax.axhline(0, color='#BDC3C7', linestyle='--', linewidth=0.8)

    # 转换网格为 Gamma 坐标
    X = analysis_dict["grid_X"]
    Y = analysis_dict["grid_Y"]
    Z = X + 1j * Y
    Z0 = 50.0
    Gamma = (Z - Z0) / (Z + Z0)
    Gamma_r = Gamma.real
    Gamma_i = Gamma.imag

    Z_pae = analysis_dict["grid_PAE"]
    Z_pout = analysis_dict["grid_Pout"]

    # 绘制 PAE 等高线
    pae_levels = np.arange(60.0, 76.0, 2.0)
    cs_pae = ax.contour(Gamma_r, Gamma_i, Z_pae, levels=pae_levels, colors='#2980B9', linewidths=1.5)
    ax.clabel(cs_pae, inline=True, fontsize=8, fmt='%.0f%%')

    # 绘制 Pout 等高线
    pout_levels = np.arange(41.0, 43.5, 0.5)
    cs_pout = ax.contour(Gamma_r, Gamma_i, Z_pout, levels=pout_levels, colors='#C0392B', linestyles='--', linewidths=1.5)
    ax.clabel(cs_pout, inline=True, fontsize=8, fmt='%.1f')

    # 转换标注点
    def z_to_gamma(z_val):
        g = (z_val - 50.0) / (z_val + 50.0)
        return g.real, g.imag

    z_pae = analysis_dict["z_opt_pae"]
    z_pout = analysis_dict["z_opt_pout"]
    z_trade = analysis_dict["z_tradeoff"]
    z_ref = config.Z_TARGET_REF

    g_pae_r, g_pae_i = z_to_gamma(z_pae)
    g_pout_r, g_pout_i = z_to_gamma(z_pout)
    g_trade_r, g_trade_i = z_to_gamma(z_trade)
    g_ref_r, g_ref_i = z_to_gamma(z_ref)

    ax.plot(g_pae_r, g_pae_i, 'o', color='#27AE60', markersize=10, markeredgecolor='black', label=f'Z_opt(PAE): {z_pae.real:.1f}+j{z_pae.imag:.1f} Ω')
    ax.plot(g_pout_r, g_pout_i, 's', color='#E74C3C', markersize=10, markeredgecolor='black', label=f'Z_opt(Pout): {z_pout.real:.1f}+j{z_pout.imag:.1f} Ω')
    ax.plot(g_trade_r, g_trade_i, '*', color='#F39C12', markersize=13, markeredgecolor='black', label=f'Z_tradeoff: {z_trade.real:.1f}+j{z_trade.imag:.1f} Ω')
    ax.plot(g_ref_r, g_ref_i, '^', color='#8E44AD', markersize=11, markeredgecolor='black', label=f'Z_ref: {z_ref.real:.2f}+j{z_ref.imag:.2f} Ω')

    ax.set_xlim(-1.1, 1.1)
    ax.set_ylim(-1.1, 1.1)
    ax.set_aspect('equal')
    ax.set_title(f"CGH40010F GaN PA (2.4 GHz) —— 史密斯圆图负载牵引等高线 (Smith Chart Load-Pull)\n"
                 f"蓝实线: PAE (%) | 红虚线: Pout (dBm)", fontsize=12, fontweight='bold', pad=12)
    ax.legend(loc='lower left', framealpha=0.9, fontsize=9)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300)
    plt.close()
