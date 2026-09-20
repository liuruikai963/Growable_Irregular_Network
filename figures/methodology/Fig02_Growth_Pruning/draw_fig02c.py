import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import os

def draw_bracket(ax, p1, p2, depth, text, direction='up', color='#034E7B', lw=1.3, fontsize=9, text_offset=0.04):
    """Draw Chen-style bracket with pointed apex in the middle."""
    x1, y1 = p1
    x2, y2 = p2
    
    if direction == 'up':
        xm = (x1 + x2) / 2.0
        ym = y1 + depth
        xs = [x1, x1, xm, x2, x2]
        ys = [y1, ym - depth*0.2, ym, ym - depth*0.2, y2]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round')
        ax.text(xm, ym + text_offset, text, ha='center', va='bottom', fontsize=fontsize, 
                fontweight='bold', color=color, family='serif')
    elif direction == 'down':
        xm = (x1 + x2) / 2.0
        ym = y1 - depth
        xs = [x1, x1, xm, x2, x2]
        ys = [y1, ym + depth*0.2, ym, ym + depth*0.2, y2]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round')
        ax.text(xm, ym - text_offset, text, ha='center', va='top', fontsize=fontsize, 
                fontweight='bold', color=color, family='serif')
    elif direction == 'right':
        ym = (y1 + y2) / 2.0
        xm = x1 + depth
        xs = [x1, xm - depth*0.2, xm, xm - depth*0.2, x2]
        ys = [y1, y1, ym, y2, y2]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round')
        ax.text(xm + text_offset, ym, text, ha='left', va='center', fontsize=fontsize, 
                fontweight='bold', color=color, family='serif')
    elif direction == 'left':
        ym = (y1 + y2) / 2.0
        xm = x1 - depth
        xs = [x1, xm + depth*0.2, xm, xm + depth*0.2, x2]
        ys = [y1, y1, ym, y2, y2]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round')
        ax.text(xm - text_offset, ym, text, ha='right', va='center', fontsize=fontsize, 
                fontweight='bold', color=color, family='serif')

def create_fig02c():
    plt.rcParams['font.family'] = 'DejaVu Sans'
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.8, 6.6), dpi=300)
    fig.patch.set_facecolor('white')

    # Color palette strictly following Chen 2026
    c_tl = '#000000'
    c_n = '#E50914'
    c_cap = '#1F4E79'
    c_line = '#444444'
    c_strip = '#D49B3E'
    c_strip_edge = '#5C3D06'
    c_center = '#1F77B4'
    c_arrow = '#2CA02C'
    c_inv_dc = '#2CA02C'

    # ==========================================
    # (a) TOPOLOGICAL INVARIANTS PROTECTION
    # ==========================================
    ax1.set_facecolor('white')
    ax1.set_xlim(0, 10.8)
    ax1.set_ylim(-0.55, 2.9)
    ax1.axis('off')

    # Title (a)
    ax1.text(0.1, 2.65, r"$\mathbf{(a)\ Three-Port\ Topological\ Invariant\ Hard\ Guardrails}$", 
             fontsize=12, fontweight='bold', color='#111111', ha='left', va='center')

    # --- Left: Bipartite Graph with 3-Port & Invariants ---
    p_drain = (0.5, 0.9)    # N1: Port 1 Drain
    tl_main = (1.5, 0.9)    # TL1
    n_mid   = (2.5, 0.9)    # N2: Internal Junction
    c_blk   = (3.5, 0.9)    # C_block node
    p_rf    = (4.5, 0.9)    # N3: Port 2 RF Out
    
    # VDD Bias Branch
    tl_bias = (2.5, 1.55)   # TL_bias
    n_vdd   = (2.5, 2.15)   # N4: Port 3 VDD
    c_byp   = (3.5, 2.15)   # C_bypass node
    n_gnd   = (4.4, 2.15)   # N_GND

    # Connection lines
    ax1.plot([p_drain[0], tl_main[0]], [p_drain[1], tl_main[1]], color=c_line, lw=2.2, zorder=1)
    ax1.plot([tl_main[0], n_mid[0]], [tl_main[1], n_mid[1]], color=c_line, lw=2.2, zorder=1)
    ax1.plot([n_mid[0], c_blk[0]], [n_mid[1], c_blk[1]], color=c_line, lw=2.2, zorder=1)
    ax1.plot([c_blk[0], p_rf[0]], [c_blk[1], p_rf[1]], color=c_line, lw=2.2, zorder=1)
    ax1.plot([n_mid[0], tl_bias[0]], [n_mid[1], tl_bias[1]], color=c_line, lw=2.2, zorder=1)
    ax1.plot([tl_bias[0], n_vdd[0]], [tl_bias[1], n_vdd[1]], color=c_line, lw=2.2, zorder=1)
    ax1.plot([n_vdd[0], c_byp[0]], [n_vdd[1], c_byp[1]], color=c_line, lw=2.2, zorder=1)
    ax1.plot([c_byp[0], n_gnd[0]], [c_byp[1], n_gnd[1]], color=c_line, lw=2.2, zorder=1)

    # Invariant DC-Pass Highlight (Green glowing path from VDD to Drain)
    ax1.plot([n_vdd[0], n_mid[0], p_drain[0]], [n_vdd[1], n_mid[1], p_drain[1]], 
             color=c_inv_dc, lw=6.5, alpha=0.35, zorder=0)

    # Invariant badges (neatly positioned)
    ax1.text(0.5, 0.30, r"$\mathbf{\mathcal{I}_{DC-Pass}}:\ R_{DC} \leq 0.3\,\Omega$" + "\n(Pure Microstrip Path)", 
             fontsize=8, color='#1E731E', ha='left', va='top', fontweight='bold')
    ax1.text(3.5, 0.30, r"$\mathbf{\mathcal{I}_{DC-Block}}:\ C_{block}$" + "\n(28V Blocked to RF)", 
             fontsize=8, color='#1F77B4', ha='center', va='top', fontweight='bold')
    ax1.text(3.95, 1.70, r"$\mathbf{\mathcal{I}_{RF-Bypass}}:\ C_{bypass}$" + "\n(RF Shunted to GND)", 
             fontsize=8, color='#7B3294', ha='center', va='top', fontweight='bold')

    # Draw Nodes
    r_tl = 0.20
    r_n = 0.16

    # Network nodes (Red)
    for pos, lbl in [(p_drain, 'P1'), (n_mid, 'N2'), (p_rf, 'P2'), (n_vdd, 'P3'), (n_gnd, 'GND')]:
        circle = plt.Circle(pos, r_n, color=c_n, ec='#8B0000', lw=1.2, zorder=3)
        ax1.add_patch(circle)
        ax1.text(pos[0], pos[1], lbl, color='white', fontsize=7.5, fontweight='bold', ha='center', va='center', zorder=4)

    # Transmission line elements (Black)
    for pos, lbl in [(tl_main, 'TL1'), (tl_bias, 'TL_b')]:
        circle = plt.Circle(pos, r_tl, color=c_tl, ec='#222222', lw=1.2, zorder=3)
        ax1.add_patch(circle)
        ax1.text(pos[0], pos[1], lbl, color='white', fontsize=7.5, fontweight='bold', ha='center', va='center', zorder=4)

    # Capacitor elements (Deep Blue)
    for pos, lbl in [(c_blk, 'C_blk'), (c_byp, 'C_byp')]:
        circle = plt.Circle(pos, r_tl, color=c_cap, ec='#08306B', lw=1.2, zorder=3)
        ax1.add_patch(circle)
        ax1.text(pos[0], pos[1], lbl, color='white', fontsize=6.8, fontweight='bold', ha='center', va='center', zorder=4)

    # --- Center: Green Transition Arrow ---
    arrow = patches.FancyArrow(4.9, 0.9, 0.82, 0.0, width=0.35, head_width=0.68, head_length=0.40,
                              fc=c_arrow, ec='#1E731E', lw=1.2, zorder=2)
    ax1.add_patch(arrow)
    ax1.text(5.31, 1.38, "Bipartite-to-Layout\nMapping", ha='center', va='bottom', 
             fontsize=8, fontweight='bold', color='#1E731E')

    # --- Right: Physical Layout with 3-Ports and Invariant Protection ---
    y_m = 0.9
    w_m = 0.44
    y_bot_m = y_m - w_m/2.0

    # Drain pad (P1)
    p1_pad = patches.Rectangle((6.2, y_bot_m-0.08), 0.5, w_m+0.16, fc='#B8860B', ec='#5C3D06', lw=1.4, zorder=2)
    ax1.add_patch(p1_pad)
    ax1.text(6.45, y_m, "P1:Drain", color='white', fontsize=7, fontweight='bold', ha='center', va='center', rotation=90, zorder=4)

    # Main microstrip line
    rect_main = patches.Rectangle((6.7, y_bot_m), 1.4, w_m, fc=c_strip, ec=c_strip_edge, lw=1.4, zorder=2)
    ax1.add_patch(rect_main)

    # C_block 0402 component pads
    cblk_pad1 = patches.Rectangle((8.1, y_bot_m), 0.28, w_m, fc='#E0E0E0', ec='#333333', lw=1.2, zorder=2)
    cblk_comp = patches.Rectangle((8.38, y_bot_m+0.05), 0.28, w_m-0.10, fc='#1F4E79', ec='#08306B', lw=1.2, zorder=3)
    cblk_pad2 = patches.Rectangle((8.66, y_bot_m), 0.28, w_m, fc='#E0E0E0', ec='#333333', lw=1.2, zorder=2)
    ax1.add_patch(cblk_pad1)
    ax1.add_patch(cblk_comp)
    ax1.add_patch(cblk_pad2)
    ax1.text(8.52, y_m, r"$C_{blk}$", color='white', fontsize=7, fontweight='bold', ha='center', va='center', zorder=4)

    # RF Out pad (P2)
    p2_pad = patches.Rectangle((8.94, y_bot_m-0.08), 0.8, w_m+0.16, fc='#B8860B', ec='#5C3D06', lw=1.4, zorder=2)
    ax1.add_patch(p2_pad)
    ax1.text(9.34, y_m, "P2:RF Out (50Ω)", color='white', fontsize=7, fontweight='bold', ha='center', va='center', zorder=4)

    # Bias line (vertical)
    w_b = 0.32
    l_b = 0.90
    x_b = 7.4 - w_b/2.0
    rect_bias = patches.Rectangle((x_b, y_m + w_m/2.0), w_b, l_b, fc=c_strip, ec=c_strip_edge, lw=1.4, zorder=2)
    ax1.add_patch(rect_bias)

    # VDD pad (P3)
    p3_pad = patches.Rectangle((x_b-0.25, y_m + w_m/2.0 + l_b), w_b+0.5, 0.42, fc='#B8860B', ec='#5C3D06', lw=1.4, zorder=2)
    ax1.add_patch(p3_pad)
    ax1.text(7.4, y_m + w_m/2.0 + l_b + 0.21, "P3:VDD (28V)", color='white', fontsize=7, fontweight='bold', ha='center', va='center', zorder=4)

    # Bypass capacitor to Ground pad
    cbyp_comp = patches.Rectangle((x_b + w_b + 0.32, y_m + w_m/2.0 + l_b + 0.07), 0.45, 0.28, fc='#1F4E79', ec='#08306B', lw=1.2, zorder=3)
    gnd_via = plt.Circle((x_b + w_b + 1.05, y_m + w_m/2.0 + l_b + 0.21), 0.15, color='#555555', ec='#111111', lw=1.2, zorder=3)
    ax1.add_patch(cbyp_comp)
    ax1.add_patch(gnd_via)
    ax1.plot([x_b+w_b+0.25, x_b+w_b+0.32], [y_m + w_m/2.0 + l_b + 0.21, y_m + w_m/2.0 + l_b + 0.21], color='#333333', lw=1.5)
    ax1.plot([x_b+w_b+0.77, x_b+w_b+0.90], [y_m + w_m/2.0 + l_b + 0.21, y_m + w_m/2.0 + l_b + 0.21], color='#333333', lw=1.5)
    ax1.text(x_b + w_b + 0.54, y_m + w_m/2.0 + l_b + 0.21, r"$C_{byp}$", color='white', fontsize=6.8, fontweight='bold', ha='center', va='center', zorder=4)
    ax1.text(x_b + w_b + 1.05, y_m + w_m/2.0 + l_b + 0.21, "VIA", color='white', fontsize=5.8, fontweight='bold', ha='center', va='center', zorder=4)

    # Centerlines
    ax1.plot([6.7, 8.1], [y_m, y_m], color=c_center, ls='--', lw=1.2, zorder=3)
    ax1.plot([7.4, 7.4], [y_m, y_m + w_m/2.0 + l_b], color=c_center, ls='--', lw=1.2, zorder=3)

    # Separator line
    ax1.plot([0.2, 10.5], [-0.50, -0.50], color='#CCCCCC', lw=1.0, ls=':')


    # ==========================================
    # (b) SEEDLING IMMUNITY PROTECTION
    # ==========================================
    ax2.set_facecolor('white')
    ax2.set_xlim(0, 10.8)
    ax2.set_ylim(-0.55, 2.9)
    ax2.axis('off')

    # Title (b)
    ax2.text(0.1, 2.65, r"$\mathbf{(b)\ Newborn\ Seedling\ Grace-Period\ Immunity\ Mechanism\ (\tau_{grace}\ Protection)}$", 
             fontsize=11.5, fontweight='bold', color='#111111', ha='left', va='center')

    # --- Left: Bipartite Graph with Newborn Seedling ---
    n1_s = (0.6, 0.9)
    tl1_s = (1.7, 0.9)
    n2_s = (2.8, 0.9)
    tl2_s = (3.9, 0.9)
    n3_s = (5.0, 0.9)
    
    # Newborn seedling branch attached to N2
    tls_seed = (2.8, 1.65)
    n4_seed = (2.8, 2.25)

    ax2.plot([n1_s[0], tl1_s[0]], [n1_s[1], tl1_s[1]], color=c_line, lw=2.2, zorder=1)
    ax2.plot([tl1_s[0], n2_s[0]], [tl1_s[1], n2_s[1]], color=c_line, lw=2.2, zorder=1)
    ax2.plot([n2_s[0], tl2_s[0]], [n2_s[1], tl2_s[1]], color=c_line, lw=2.2, zorder=1)
    ax2.plot([tl2_s[0], n3_s[0]], [tl2_s[1], n3_s[1]], color=c_line, lw=2.2, zorder=1)
    ax2.plot([n2_s[0], tls_seed[0]], [n2_s[1], tls_seed[1]], color=c_line, lw=2.2, zorder=1)
    ax2.plot([tls_seed[0], n4_seed[0]], [tls_seed[1], n4_seed[1]], color=c_line, lw=2.2, zorder=1)

    # Immunity Shield Aura in Bipartite Graph
    shield_box = patches.FancyBboxPatch((2.05, 1.35), 1.5, 1.15, boxstyle="round,pad=0.1,rounding_size=0.2",
                                        fc='#FFF8E7', ec='#FFB000', ls='-', lw=2.0, zorder=0)
    ax2.add_patch(shield_box)
    ax2.text(3.75, 1.95, r"$\mathbf{Age \leq \tau_{grace}}$" + "\n" + r"$\mathbf{P_{prune} \equiv 0}$" + "\n(Immunity Protection)", 
             fontsize=8.5, color='#D95F02', ha='left', va='center', fontweight='bold')

    # Draw Nodes
    for pos, lbl in [(n1_s, 'N1'), (n2_s, 'N2'), (n3_s, 'N3'), (n4_seed, 'N4')]:
        circle = plt.Circle(pos, r_n, color=c_n, ec='#8B0000', lw=1.2, zorder=3)
        ax2.add_patch(circle)
        ax2.text(pos[0], pos[1], lbl, color='white', fontsize=8, fontweight='bold', ha='center', va='center', zorder=4)

    for pos, lbl in [(tl1_s, 'TL1'), (tl2_s, 'TL2')]:
        circle = plt.Circle(pos, r_tl, color=c_tl, ec='#222222', lw=1.2, zorder=3)
        ax2.add_patch(circle)
        ax2.text(pos[0], pos[1], lbl, color='white', fontsize=8, fontweight='bold', ha='center', va='center', zorder=4)

    # Seedling node (with golden halo)
    circle_seed_glow = plt.Circle(tls_seed, r_tl+0.06, color='#FFD700', alpha=0.5, zorder=2)
    circle_seed = plt.Circle(tls_seed, r_tl, color=c_tl, ec='#FFB000', lw=2.0, zorder=3)
    ax2.add_patch(circle_seed_glow)
    ax2.add_patch(circle_seed)
    ax2.text(tls_seed[0], tls_seed[1], 'TL_seed', color='#FFD700', fontsize=6.8, fontweight='bold', ha='center', va='center', zorder=4)

    # --- Center: Green Transition Arrow ---
    arrow2 = patches.FancyArrow(5.4, 0.9, 0.82, 0.0, width=0.35, head_width=0.68, head_length=0.40,
                               fc=c_arrow, ec='#1E731E', lw=1.2, zorder=2)
    ax2.add_patch(arrow2)
    ax2.text(5.81, 1.38, "Bipartite-to-Layout\nMapping", ha='center', va='bottom', 
             fontsize=8, fontweight='bold', color='#1E731E')

    # --- Right: Microstrip Layout with Seedling Protection ---
    w_main = 0.48
    y_bot_s = 0.9 - w_main/2.0

    rect_main_s = patches.Rectangle((6.7, y_bot_s), 3.2, w_main, fc=c_strip, ec=c_strip_edge, lw=1.4, zorder=2)
    ax2.add_patch(rect_main_s)

    # Newborn Seedling Stub (with golden immunity border)
    w_stub = 0.38
    l_stub = 0.95
    x_stub = 8.3 - w_stub/2.0
    rect_seed = patches.Rectangle((x_stub, 0.9 + w_main/2.0), w_stub, l_stub, fc=c_strip, ec='#FFB000', lw=2.2, zorder=2)
    ax2.add_patch(rect_seed)

    # Golden outline around seedling
    seed_shield = patches.Rectangle((x_stub-0.08, 0.9 + w_main/2.0), w_stub+0.16, l_stub+0.08, 
                                    fc='none', ec='#FFB000', ls='-', lw=1.8, zorder=4)
    ax2.add_patch(seed_shield)
    ax2.text(x_stub + w_stub + 0.28, 0.9 + w_main/2.0 + l_stub/2.0, 
             "[Seedling Protection]\nProtected for Local Tuning\nUntil Maturity", 
             fontsize=8, color='#D95F02', ha='left', va='center', fontweight='bold')

    # Centerlines
    ax2.plot([6.7, 9.9], [0.9, 0.9], color=c_center, ls='--', lw=1.2, zorder=3)
    ax2.plot([8.3, 8.3], [0.9, 0.9 + w_main/2.0 + l_stub], color=c_center, ls='--', lw=1.2, zorder=3)

    # Dimensions
    draw_bracket(ax2, (6.7, y_bot_s), (9.9, y_bot_s), 0.16, r"$L_{main}$", direction='down')
    draw_bracket(ax2, (9.9, y_bot_s), (9.9, y_bot_s+w_main), 0.16, r"$W_0$", direction='right')
    draw_bracket(ax2, (x_stub, 0.9 + w_main/2.0 + l_stub), (x_stub+w_stub, 0.9 + w_main/2.0 + l_stub), 0.14, r"$W_{seed}$", direction='up')
    draw_bracket(ax2, (x_stub, 0.9 + w_main/2.0), (x_stub, 0.9 + w_main/2.0 + l_stub), 0.14, r"$L_{seed}$", direction='left')

    plt.tight_layout()

    out_dir = r"d:\study\research\project\HFSS\Growable_Irregular_Network\figures\methodology\Fig02_Growth_Pruning"
    png_path = os.path.join(out_dir, "Fig02c_Topological_Protection.png")
    pdf_path = os.path.join(out_dir, "Fig02c_Topological_Protection.pdf")
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, format='pdf', bbox_inches='tight')
    plt.close()
    print(f"Saved Fig02c to {png_path} and {pdf_path}")

if __name__ == '__main__':
    create_fig02c()
