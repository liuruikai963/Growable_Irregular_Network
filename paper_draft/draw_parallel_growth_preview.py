"""MWTL Fig. 2, single-column review drawing. Coordinates in millimetres."""
from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
from draw_v42_framework_pipeline import draw_polyline_arrow

W, H = 83.4, 61
plt.rcParams.update({"font.family": ["Times New Roman", "SimSun"],
                     "mathtext.fontset": "stix", "svg.fonttype": "path"})
fig = plt.figure(figsize=(W/25.4, H/25.4), dpi=300)
ax = fig.add_axes([0, 0, 1, 1], xlim=(0, W), ylim=(H, 0))
ax.set_axis_off()
ink, blue = "#141c23", "#0f4d92"
mid = W/2
english = "--en" in sys.argv
translations = {
    "输入、输出网络二部图初始化": "Initialize both bipartite graphs",
    "输入侧：源牵引阻抗目标": "Input: source-pull targets",
    "输出侧：负载牵引阻抗目标": "Output: load-pull targets",
    "双侧并行无源生长": "Parallel growth of passive networks",
    "提取等效两端口 S 参数": "Extract two-port $S$-parameters",
    "解析预测多频阻抗轨迹": "Predict impedance trajectories",
    "方向与瓶颈频点预剪枝": "Prune by direction and\nworst-case mismatch",
    "ADS 无源仿真与择优保留": "Simulate in ADS and select",
    "终止生长？": "Stop growth?",
    "否": "No", "是": "Yes",
    "输入匹配网络": "Input matching",
    "输出匹配网络": "Output matching",
    "CGH40010F 模型": "CGH40010F model",
    "完整有源功放网表": "Complete PA netlist",
    "HB + CMA-ES 联合优化": "HB + CMA-ES joint optimization",
}

def label(x, y, s, size=7, **style):
    if english:
        s = translations.get(s,s)
        size = min(size,6.4)
    ax.text(x, y, s, ha="center", va="center", fontsize=size, linespacing=.98, **style)

def box(x, y, width, s, fill="white", h=3.95, **style):
    if english:
        if s == "方向与瓶颈频点预剪枝":
            h = 4.7
            style["size"] = 6.1
    ax.add_patch(Rectangle((x-width/2, y-h/2), width, h, fc=fill, ec=ink, lw=.48))
    label(x, y, s, **style)

def arrow(*points):
    draw_polyline_arrow(ax, points, color=ink, lw=.5, ms=4.4)

def line(*points):
    ax.plot(*zip(*points), color=ink, lw=.5)

for i, (a, b, fc) in enumerate([(.25,11.7,"#fffaf4"),(12.4,45.7,"#f4f8fc"),
                                (46.4,60.75,"#f8f9f8")], 1):
    ax.add_patch(Rectangle((.3,a),W-.6,b-a,fc=fc,ec="#637483",lw=.43,
                           ls=(0,(3,2)),zorder=-2))
    label(5.1,a+1.65,f"Step {i}",6.4,weight="bold",family="Times New Roman",color=blue)

box(mid,3.1,40,"输入、输出网络二部图初始化")
label(mid,13.86,"双侧并行无源生长",6.6,color=blue)
line((mid,5.1),(mid,5.95))
for side, name, target in [(-1,"输入","源牵引"),(1,"输出","负载牵引")]:
    x = mid + side*18
    outer = mid + side*37.8
    arrow((mid,5.95),(x,5.95),(x,7.1))
    box(x,9.1,31.6,f"{name}侧：{target}阻抗目标","#fff0df")
    top = 11.1
    steps = (["提取等效两端口 S 参数","解析预测多频阻抗轨迹",
              "方向与瓶颈频点预剪枝","ADS 无源仿真与择优保留"] if english else
             ["父代等效两端口 S 参数提取","子代多频阻抗轨迹预测",
              "目标方向引导与背离剪枝","ADS 寄生校核与轨迹反馈"])
    width = 31.6 if english else 34.2
    for y, s in zip([17.1,22.8,28.5,34.2],steps):
        half = 2.35 if english and y == 28.5 else 2
        arrow((x,top),(x,y-half))
        box(x,y,width,s,"#dceaf7" if y == 28.5 else "white",
            size=6.8)
        top = y+half
    arrow((x,top),(x,37.9))
    ax.add_patch(Polygon([(x,37.9),(x+11,41.2),(x,44.5),(x-11,41.2)],
                         fc="#fff1dd",ec=ink,lw=.48))
    label(x,41.2,"终止生长？",6.8)
    arrow((x+side*11,41.2),(outer,41.2),(outer,17.1),(x+side*width/2,17.1))
    label(x+side*14,39.6,"否",6.5)
    label(x-side*7,44.35,"是",6.2)
    end = mid+side*21.8
    arrow((x,44.5),(x,47.2),(end,47.2),(end,48.7))
    box(end,50.7,18.6,name+"匹配网络","#e8f2fc")
    line((end,52.7),(end,54),(mid,54))

box(mid,50.7,22.3,"CGH40010F 模型","#fff0df")
line((mid,52.7),(mid,54))
if english:
    ax.plot([mid,26],[54,54],"o",ms=1.7,color=ink)
    arrow((26,54),(26,56))
    box(26,58,26,"完整有源功放网表")
    arrow((39,58),(42.7,58))
    box(59.7,58,34,"HB + CMA-ES 联合优化","#dceaf7")
else:
    ax.plot(mid,54,"o",ms=1.7,color=ink)
    arrow((mid,54),(mid,56))
    box(mid,58,34,"HB + CMA-ES 联合优化","#dceaf7")
out = Path(__file__).parent/"preview"/"Fig_MWTL_Parallel_Compact"
if english:
    out = out.with_name(out.name + "_EN")
out.parent.mkdir(exist_ok=True)
fig.savefig(out.with_suffix(".svg"))
fig.savefig(out.with_suffix(".png"),dpi=600)
