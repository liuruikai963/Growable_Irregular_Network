# -*- coding: utf-8 -*-
"""
IEEE Transactions 标准三线表: 版本七 vs 版本八 对标 (He / Chen / 上一版 / 最新版)
表头 11 项指标顺序不可变; 纵轴四行体系固定。输出高清 PNG 到 results/。
"""
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
matplotlib.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'SimSun']
matplotlib.rcParams['axes.unicode_minus'] = False

OUT = r"d:\study\research\project\HFSS\Growable_Irregular_Network\results"
os.makedirs(OUT, exist_ok=True)
SAVE = os.path.join(OUT, "对照矩阵_版本七vs版本八_三线表.png")

# 表头 11 项 (列)
headers = [
    "组别", "年份", "工作频段\n(GHz)", "饱和功率\nPout (dBm)",
    "附加效率 PAE\n额定/峰值 (%)", "增益\nGain (dB)",
    "带内匹配\nS11 (dB)", "主通路\nS21 (dB)", "电源隔离\nS31 (dB)",
    "直流功耗\nPdc (W)", "元件规模",
]

# 四行数据
rows = [
    ["He 等\n(杭电学长)", "2026", "1.0–3.5", "40.0~41.8",
     "63.0~75.1 (DE)", "10.0~11.5", "-10~-14", "-0.25~-0.40", "—", "—",
     "6 段级联微带\n(仅含偏置支节)", ],
    ["Chen 等\n(滑铁卢大学)", "2026", "1.3–2.7", "39.8~41.9",
     "50.2~68.4", "9.8~11.9", "~-12", "-0.30~-0.50", "—", "—",
     "8~12 根微带\n(纯二端口无供电)", ],
    ["This Work\n上一版本 V7", "2026", "1.8–3.6", "41.31\n(中心42.52)",
     "72.30 / 76.66", "9.52", "-13.93", "-0.37", "-30.59", "23.01",
     "6 根\n(2段主干+3枝节+偏置)", ],
    ["This Work\n最新版本 V8", "2026", "1.8–3.6", "42.24\n(中心43.12)",
     "67.73 / 71.02", "10.12", "-17.15", "-0.155", "-30.12", "26.73",
     "6 根\n(4段主干+2偏置,无枝节)", ],
]

ncols = len(headers)
nrows = len(rows)

fig, ax = plt.subplots(figsize=(15.2, 3.5), dpi=200)
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis('off')

# 列宽 (11 列自适应)
col_w = 1.0 / ncols
cell_h = 0.16
top0 = 0.94

def draw_text(ax, cx, cy, s, size=8.5, weight='normal', color='black', ha='center'):
    ax.text(cx, cy, s, ha=ha, va='center', fontsize=size, weight=weight, color=color)

# 表头
hc = top0
xc_headers = [col_w * (i + 0.5) for i in range(ncols)]
for i, h in enumerate(headers):
    draw_text(ax, xc_headers[i], hc, h, size=8.5, weight='bold')

# 数据行
rows_y0 = hc - 0.10
rh = 0.15
for r, row in enumerate(rows):
    cy = rows_y0 - (r + 1) * rh + rh / 2
    for i, val in enumerate(row):
        bold = r >= 2  # 本工作行加粗
        color = 'black'
        if r == 2:
            color = '#b03a2e'
        if r == 3:
            color = '#1a5276'
        draw_text(ax, xc_headers[i], cy, val, size=8.5, weight='bold' if bold else 'normal', color=color)

# 三线表线 (顶线 / 表头下线 / 底线)
def hline(y, lw):
    ax.add_line(Line2D([0, 1], [y, y], color='black', lw=lw, transform=ax.transData))
top_line = top0 + 0.055
bot_line = rows_y0 - nrows * rh - 0.045
hline(top_line, 1.6)
hline(top0 + 0.0, 0.9)      # 表头下细线
hline(bot_line, 1.6)

# 组别列: 在表头下加左侧分隔 (三线表不带竖线, 跳过)

ax.text(0.5, bot_line - 0.05, "数据源: My_Optimizer 双保真度 S+HB 级联闭环进化 (CGH40010F, VDS=28V, 1.8–3.6 GHz)",
        ha='center', va='center', fontsize=7.5, color='#555555')

plt.tight_layout(pad=0.6)
plt.savefig(SAVE, bbox_inches='tight', facecolor='white', dpi=200)
print("SAVED:", SAVE)