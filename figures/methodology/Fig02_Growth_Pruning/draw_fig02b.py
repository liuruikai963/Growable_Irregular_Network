import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import os

def draw_bracket(ax, p1, p2, depth, text, direction='up', color='#034E7B', lw=1.3, fontsize=9.5, text_offset=0.04):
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

def create_fig02b():
    plt.rcParams['font.family'] = 'DejaVu Sans'
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 6.2), dpi=300)
    fig.patch.set_facecolor('white')

    # Color palette strictly following Chen 2026
    c_tl = '#000000'
    c_n = '#E50914'
    c_line = '#444444'
    c_strip = '#D49B3E'
    c_strip_edge = '#5C3D06'
    c_center = '#1F77B4'
    c_bracket = '#034E7B'
    c_arrow = '#2CA02C'
    c_prune_alert = '#D95F02'

    # ==========================================
    # (a) BEFORE PRUNING
    # ==========================================
    ax1.set_facecolor('white')
    ax1.set_xlim(0, 10.5)
    ax1.set_ylim(-0.4, 2.7)
    ax1.axis('off')

    # Title (a)
    ax1.text(0.1, 2.5, r"$\mathbf{(a)\ Before\ Pruning:\ Network\ with\ Redundant\ Open\ Stub}$", 
             fontsize=12, fontweight='bold', color='#111111', ha='left', va='center')

    # --- Left: Bipartite Graph ---
    n1 = (0.5, 0.8)
    tl1 = (1.4, 0.8)
    n2 = (2.3, 0.8)
    tl2 = (3.2, 0.8)
    n3 = (4.1, 0.8)
    
    # Stub branch attached to N2
    tls = (2.3, 1.45)
    n4 = (2.3, 2.05)

    # Connecting lines
    ax1.plot([n1[0], tl1[0]], [n1[1], tl1[1]], color=c_line, lw=2.5, zorder=1)
    ax1.plot([tl1[0], n2[0]], [tl1[1], n2[1]], color=c_line, lw=2.5, zorder=1)
    ax1.plot([n2[0], tl2[0]], [n2[1], tl2[1]], color=c_line, lw=2.5, zorder=1)
    ax1.plot([tl2[0], n3[0]], [tl2[1], n3[1]], color=c_line, lw=2.5, zorder=1)
    ax1.plot([n2[0], tls[0]], [n2[1], tls[1]], color=c_line, lw=2.5, zorder=1)
    ax1.plot([tls[0], n4[0]], [tls[1], n4[1]], color=c_line, lw=2.5, zorder=1)

    # Highlight redundant stub in bipartite graph
    prune_box = patches.FancyBboxPatch((1.65, 1.15), 1.9, 1.18, boxstyle="round,pad=0.08,rounding_size=0.15",
                                       fc='#FFF3EE', ec=c_prune_alert, ls='--', lw=1.4, zorder=0)
    ax1.add_patch(prune_box)
    ax1.text(3.7, 1.75, r"$\mathbf{E_{stub} \approx 0}$" + "\n" + r"$\mathbf{P_{prune} \to 1.0}$", 
             fontsize=9, color=c_prune_alert, ha='left', va='center', fontweight='bold')

    # Draw Nodes
    r_tl = 0.23
    r_n = 0.17

    # Network nodes (Red)
    for pos, lbl in [(n1, 'N1'), (n2, 'N2'), (n3, 'N3'), (n4, 'N4')]:
        circle = plt.Circle(pos, r_n, color=c_n, ec='#8B0000', lw=1.2, zorder=3)
        ax1.add_patch(circle)
        ax1.text(pos[0], pos[1], lbl, color='white', fontsize=8.5, fontweight='bold', ha='center', va='center', zorder=4)

    # Element nodes (Black)
    for pos, lbl in [(tl1, 'TL1'), (tl2, 'TL2'), (tls, 'TLs')]:
        circle = plt.Circle(pos, r_tl, color=c_tl, ec='#222222', lw=1.2, zorder=3)
        ax1.add_patch(circle)
        ax1.text(pos[0], pos[1], lbl, color='white', fontsize=8.5, fontweight='bold', ha='center', va='center', zorder=4)

    # Sub-labels for TLs
    ax1.text(tl1[0], tl1[1]-0.36, r"$W_1, L_1$", fontsize=8, color='#333333', ha='center', va='center')
    ax1.text(tl2[0], tl2[1]-0.36, r"$W_2, L_2$", fontsize=8, color='#333333', ha='center', va='center')
    ax1.text(tls[0]-0.35, tls[1], r"$W_s, L_s$", fontsize=8, color=c_prune_alert, ha='right', va='center')

    # --- Center: Green Transition Arrow ---
    arrow = patches.FancyArrow(4.8, 0.8, 0.85, 0.0, width=0.36, head_width=0.70, head_length=0.42,
                              fc=c_arrow, ec='#1E731E', lw=1.2, zorder=2)
    ax1.add_patch(arrow)
    ax1.text(5.22, 1.30, "Bipartite-to-Layout\nMapping", ha='center', va='bottom', 
             fontsize=8, fontweight='bold', color='#1E731E')

    # --- Right: Microstrip Physical Layout ---
    w_main = 0.5
    y_bot = 0.8 - w_main/2.0
    
    # Section 1 (TL1)
    rect_tl1 = patches.Rectangle((6.3, y_bot), 1.6, w_main, fc=c_strip, ec=c_strip_edge, lw=1.5, zorder=2)
    ax1.add_patch(rect_tl1)
    
    # Section 2 (TL2)
    rect_tl2 = patches.Rectangle((7.9, y_bot), 1.6, w_main, fc=c_strip, ec=c_strip_edge, lw=1.5, zorder=2)
    ax1.add_patch(rect_tl2)

    # Stub (TLs): vertical open stub
    w_s = 0.40
    l_s = 1.05
    x_s = 7.9 - w_s/2.0
    rect_tls = patches.Rectangle((x_s, 0.8 + w_main/2.0), w_s, l_s, fc=c_strip, ec=c_strip_edge, lw=1.5, zorder=2)
    ax1.add_patch(rect_tls)

    # Centerlines (dashed cyan)
    ax1.plot([6.3, 9.5], [0.8, 0.8], color=c_center, ls='--', lw=1.2, zorder=3)
    ax1.plot([7.9, 7.9], [0.8, 0.8 + w_main/2.0 + l_s], color=c_center, ls='--', lw=1.2, zorder=3)

    # Pruning alert on stub
    stub_alert_box = patches.Rectangle((x_s-0.08, 0.8 + w_main/2.0), w_s+0.16, l_s+0.08, 
                                      fc='none', ec=c_prune_alert, ls='--', lw=1.8, zorder=4)
    ax1.add_patch(stub_alert_box)
    ax1.text(x_s + w_s + 0.28, 0.8 + w_main/2.0 + l_s/2.0, "✂ Pruning Candidate\n(Near-Zero Current)", 
             fontsize=8.5, color=c_prune_alert, ha='left', va='center', fontweight='bold')

    # Dimensions
    draw_bracket(ax1, (6.3, y_bot), (7.9, y_bot), 0.16, r"$L_1$", direction='down')
    draw_bracket(ax1, (7.9, y_bot), (9.5, y_bot), 0.16, r"$L_2$", direction='down')
    draw_bracket(ax1, (9.5, y_bot), (9.5, y_bot+w_main), 0.16, r"$W_0$", direction='right')
    draw_bracket(ax1, (x_s, 0.8 + w_main/2.0 + l_s), (x_s+w_s, 0.8 + w_main/2.0 + l_s), 0.14, r"$W_s$", direction='up')
    draw_bracket(ax1, (x_s, 0.8 + w_main/2.0), (x_s, 0.8 + w_main/2.0 + l_s), 0.14, r"$L_s$", direction='left')

    # Boundary separator
    ax1.plot([0.2, 10.3], [-0.35, -0.35], color='#CCCCCC', lw=1.0, ls=':')


    # ==========================================
    # (b) AFTER PHYSICAL PRUNING
    # ==========================================
    ax2.set_facecolor('white')
    ax2.set_xlim(0, 10.5)
    ax2.set_ylim(-0.4, 2.7)
    ax2.axis('off')

    # Title (b)
    ax2.text(0.1, 2.5, r"$\mathbf{(b)\ Directed\ Physical\ Pruning:\ Elimination\ of\ Parasitic\ Stub}$", 
             fontsize=12, fontweight='bold', color='#111111', ha='left', va='center')

    # --- Left: Bipartite Graph ---
    n1_b = (0.5, 0.8)
    tl1_b = (1.4, 0.8)
    n2_b = (2.3, 0.8)
    tl2_b = (3.2, 0.8)
    n3_b = (4.1, 0.8)

    ax2.plot([n1_b[0], tl1_b[0]], [n1_b[1], tl1_b[1]], color=c_line, lw=2.5, zorder=1)
    ax2.plot([tl1_b[0], n2_b[0]], [tl1_b[1], n2_b[1]], color=c_line, lw=2.5, zorder=1)
    ax2.plot([n2_b[0], tl2_b[0]], [n2_b[1], tl2_b[1]], color=c_line, lw=2.5, zorder=1)
    ax2.plot([tl2_b[0], n3_b[0]], [tl2_b[1], n3_b[1]], color=c_line, lw=2.5, zorder=1)

    # Draw Nodes
    for pos, lbl in [(n1_b, 'N1'), (n2_b, 'N2'), (n3_b, 'N3')]:
        circle = plt.Circle(pos, r_n, color=c_n, ec='#8B0000', lw=1.2, zorder=3)
        ax2.add_patch(circle)
        ax2.text(pos[0], pos[1], lbl, color='white', fontsize=8.5, fontweight='bold', ha='center', va='center', zorder=4)

    for pos, lbl in [(tl1_b, 'TL1'), (tl2_b, 'TL2')]:
        circle = plt.Circle(pos, r_tl, color=c_tl, ec='#222222', lw=1.2, zorder=3)
        ax2.add_patch(circle)
        ax2.text(pos[0], pos[1], lbl, color='white', fontsize=8.5, fontweight='bold', ha='center', va='center', zorder=4)

    # Sub-labels for TLs
    ax2.text(tl1_b[0], tl1_b[1]-0.36, r"$W_1, L_1$", fontsize=8, color='#333333', ha='center', va='center')
    ax2.text(tl2_b[0], tl2_b[1]-0.36, r"$W_2, L_2$", fontsize=8, color='#333333', ha='center', va='center')

    # Success badge
    ax2.text(2.3, 1.65, "✓ Redundant Stub Successfully Pruned\n(Clean Direct Transmission Path)", 
             fontsize=9, color='#1E731E', ha='center', va='center', fontweight='bold')

    # --- Center: Green Transition Arrow ---
    arrow2 = patches.FancyArrow(4.8, 0.8, 0.85, 0.0, width=0.36, head_width=0.70, head_length=0.42,
                               fc=c_arrow, ec='#1E731E', lw=1.2, zorder=2)
    ax2.add_patch(arrow2)
    ax2.text(5.22, 1.30, "Bipartite-to-Layout\nMapping", ha='center', va='bottom', 
             fontsize=8, fontweight='bold', color='#1E731E')

    # --- Right: Microstrip Physical Layout ---
    rect_tl1_clean = patches.Rectangle((6.3, y_bot), 1.6, w_main, fc=c_strip, ec=c_strip_edge, lw=1.5, zorder=2)
    rect_tl2_clean = patches.Rectangle((7.9, y_bot), 1.6, w_main, fc=c_strip, ec=c_strip_edge, lw=1.5, zorder=2)
    ax2.add_patch(rect_tl1_clean)
    ax2.add_patch(rect_tl2_clean)

    # Centerlines
    ax2.plot([6.3, 9.5], [0.8, 0.8], color=c_center, ls='--', lw=1.2, zorder=3)

    # Dimensions
    draw_bracket(ax2, (6.3, y_bot), (7.9, y_bot), 0.16, r"$L_1$", direction='down')
    draw_bracket(ax2, (7.9, y_bot), (9.5, y_bot), 0.16, r"$L_2$", direction='down')
    draw_bracket(ax2, (9.5, y_bot), (9.5, y_bot+w_main), 0.16, r"$W_0$", direction='right')

    plt.tight_layout()
    
    out_dir = r"d:\study\research\project\HFSS\Growable_Irregular_Network\figures\methodology\Fig02_Growth_Pruning"
    png_path = os.path.join(out_dir, "Fig02b_Physical_Pruning.png")
    pdf_path = os.path.join(out_dir, "Fig02b_Physical_Pruning.pdf")
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, format='pdf', bbox_inches='tight')
    plt.close()
    print(f"Saved Fig02b to {png_path} and {pdf_path}")

if __name__ == '__main__':
    create_fig02b()
