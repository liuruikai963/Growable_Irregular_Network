"""Render the original horizontal growth-tree layout as a revision preview."""

from argparse import ArgumentParser
from pathlib import Path

import matplotlib

matplotlib.use('Agg')

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, PathPatch
from matplotlib.path import Path as PlotPath


ROOT = Path(__file__).resolve().parents[3]
PREVIEW = ROOT / 'paper_draft/preview/Fig_V42_Growth_Routes_Tree_Preview.png'
INK = '#292e32'
INITIAL = '#3c454c'
SELECTED = '#9c4a47'
CANDIDATE = '#87919a'
MUTED = '#59636c'


def render(output):
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimSun', 'DejaVu Sans']
    fig = plt.figure(figsize=(8.77, 4.19), facecolor='white')
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 1754), ylim=(838, 0), aspect='equal')
    ax.axis('off')

    initial = (162, 440)
    first = ((452, 250), (474, 460), (432, 663))
    second = ((876, 200), (834, 384), (908, 632))
    third = ((1305, 237), (1286, 421), (1331, 630))

    def curve(start, end, color=MUTED, lw=.79, bend=0):
        x0, y0 = start
        x1, y1 = end
        dx, dy = x1 - x0, y1 - y0
        controls = ((x0 + .28 * dx, y0 + .14 * dy + bend),
                    (x1 - .42 * dx, y1 - .09 * dy - bend))
        path = PlotPath((start, *controls, end), [PlotPath.MOVETO] + [PlotPath.CURVE4] * 3)
        ax.add_patch(PathPatch(path, fill=False, edgecolor=color, lw=lw, capstyle='round'))

    def network_box(point, size, color, **border):
        x, y = point
        width, height = size
        ax.add_patch(FancyBboxPatch((x-width/2, y-height/2), width, height,
                                    boxstyle='round,pad=0,rounding_size=3.2',
                                    facecolor=color, zorder=4, **border))

    def candidate(point):
        network_box(point, (30, 16), 'white', edgecolor=CANDIDATE,
                    lw=1.05, linestyle=(0, (2.6, 1.6)))

    def omitted(point):
        x, y = point
        for dx in (-10, 0, 10):
            ax.add_patch(Circle((x + dx, y), 2.3, color=MUTED, zorder=4))

    continuation_x = 1656
    headings = ((162, '初始网络'), (453, '第 1 代'), (873, '第 2 代'),
                (1311, '第 3 代'), (continuation_x, '第 $x$ 代'))
    for x, title in headings:
        ax.text(x, 44, title, color=INK, ha='center', va='center', fontsize=15,
                fontfamily='SimSun')

    # The separators show the shared selection between successive generations.
    for x in (368, 786, 1199):
        ax.plot((x, x), (112, 750), color='#bdc5cb', lw=.65, linestyle=(0, (3, 4)), zorder=0)
        ax.text(x, 91, '统一筛选', color=MUTED, ha='center', va='center', fontsize=9.4)

    # Every candidate has the same marker, including the ones selected below.
    branches = (
        (initial, ((251, 146), (326, 233), (292, 324), (333, 455),
                   (277, 537), (286, 615), (329, 680)), (298, 738)),
        (first[0], ((581, 126), (689, 151), (742, 198), (621, 236),
                    (653, 285), (735, 327)), (741, 265)),
        (first[1], ((573, 359), (679, 371), (609, 436), (712, 452),
                    (654, 502)), (749, 543)),
        (first[2], ((554, 566), (650, 570), (592, 623), (730, 635),
                    (621, 674), (699, 738)), (748, 716)),
        (second[0], ((984, 110), (1107, 122), (1016, 179), (1154, 224),
                     (1041, 247)), (1158, 301)),
        (second[1], ((959, 303), (1091, 313), (1009, 362), (1146, 429),
                     (1044, 485)), (1161, 486)),
        (second[2], ((1025, 536), (1140, 533), (1055, 600), (1165, 649),
                     (1036, 728), (1149, 705)), (1170, 745)),
        (third[0], ((1396, 121), (1487, 137), (1424, 194), (1566, 204),
                    (1440, 306)), (1562, 287)),
        (third[1], ((1374, 314), (1465, 332), (1408, 397), (1562, 423),
                    (1424, 512)), (1529, 502)),
        (third[2], ((1424, 548), (1512, 544), (1460, 595), (1562, 632),
                    (1440, 735), (1587, 735)), (1542, 690)),
    )
    for parent, points, more in branches:
        for point in points:
            curve(parent, point)
            candidate(point)
        curve(parent, (more[0] - 19, more[1]))
        omitted(more)

    selected = (
        ((326, 233), first[0], -13), ((333, 455), first[1], 14), ((329, 680), first[2], 12),
        ((742, 198), second[0], 13), ((735, 327), second[1], 0), ((730, 635), second[2], -13),
        ((1154, 224), third[0], -16), ((1140, 533), third[1], 12), ((1165, 649), third[2], 10),
    )
    for point, network, bend in selected:
        curve(point, network, color=SELECTED, lw=1.2, bend=bend)

    network_box(initial, (72, 39), INITIAL, edgecolor='none')
    for point in (*first, *second, *third):
        network_box(point, (48, 26), SELECTED, edgecolor='none')
    ax.text(continuation_x, 426, '…', ha='center', va='center', color=MUTED, fontsize=23)

    network_box((208, 798), (34, 19), INITIAL, edgecolor='none')
    network_box((522, 798), (34, 19), SELECTED, edgecolor='none')
    candidate((895, 798))
    omitted((1255, 798))
    for x, label in ((238, '初始匹配网络'), (552, '入选父代网络'),
                     (925, '待筛候选网络'), (1285, '其余候选')):
        ax.text(x, 798, label, ha='left', va='center', color=INK, fontsize=11.2)

    fig.savefig(output, dpi=200, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=PREVIEW)
    args = parser.parse_args()
    render(args.output)
