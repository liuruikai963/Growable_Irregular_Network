"""Plot one ADS impedance per completed growth round on the final passive network's lineage."""

import argparse
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
COLORS = ["#637188", "#7653a2", "#2478b0", "#00846d", "#14534c"]
TARGET_COLOR = "#e39a32"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def reflection(impedance):
    return (impedance - 50) / (impedance + 50)


def load_lineage(stage, summary_name, impedance_key, directory=RESULTS):
    folder = directory / stage
    summary = read_json(folder / summary_name)
    log = folder / PureWindowsPath(summary["history_file"]).name
    with log.open(encoding="utf-8-sig") as handle:
        history = [json.loads(line) for line in handle if line.strip()]
    if any(row.get('run_id') not in (None,summary['run_id']) for row in history):
        raise ValueError(f"Mixed run identifiers in {log}")

    final = summary["candidates"][0]
    netlist = folder / PureWindowsPath(final["path"]).name
    if hashlib.sha256(netlist.read_bytes()).hexdigest() != final["sha256"]:
        raise ValueError(f"Final netlist checksum differs from summary: {netlist}")

    # Trace the final topology backwards through complete rounds and their retained parents.
    topology = final["topology"]
    rounds = [row["generation"] for row in history if row["action"] == "round_complete"]
    if rounds != list(range(1, len(rounds) + 1)):
        raise ValueError(f"Expected consecutive completed rounds: {log}")
    lineage = []
    for number in reversed(rounds):
        matches = [row for row in history if row.get("generation") == number
                   and row.get("selected") is True and row.get("topology") == topology]
        if len(matches) != 1:
            raise ValueError(f"Round {number}: expected one retained state for {topology} in {log}")
        row = matches[0]
        lineage.append(row)
        if row['action'] != 'retained':
            topology = row['parent']

    starts = [row for row in history if row['action']=='growth_start']
    if starts:
        [start] = starts
    else:
        [start] = [row for row in history if row["action"] == "bias"
                   and row.get("generation") == 1 and row.get("topology") == topology]
    freqs = summary["provenance"]["freqs_ghz"]
    steps = []
    records = []
    for row in history:
        if row['action']=='seed_search' and row.get('status')=='ads_completed':
            records.append(('首段',row['ads_response']['points']))
        if row['action']=='bias_growth' and row.get('selected') is not False:
            records.append((f'偏置{row["stage"]}',row['metrics']['response']['points']))
    records.append(('0',start['metrics']['response']['points']))
    records.extend((str(row['generation']),row['metrics']['response']['points']) for row in reversed(lineage))
    final_points = final['metrics']['response']['points']
    if any(row['action']=='terminal_refine' and row.get('selected') and
           row.get('topology')==final['topology'] and row['metrics']['response']['points']==final_points
           for row in history):
        records.append(('精修',final_points))
    for _, points in records:
        if [point["freq_ghz"] for point in points] != freqs:
            raise ValueError(f"Round frequencies differ from run summary: {log}")
        steps.append([reflection(complex(*point[impedance_key])) for point in points])

    labels = [label for label,_ in records]
    print(f"{stage}: {summary['created_at']}, rounds {rounds}, path {' -> '.join(labels)}")
    return freqs, np.array(steps), records, summary, len(rounds)


def load_targets(path, freqs, steps, records, summary, gate):
    target = ROOT / path
    meta = summary.get('metadata', {})
    expected_sha = meta.get('target_sha256') or (meta.get('source_target_sha256') if gate else None)
    if expected_sha and hashlib.sha256(target.read_bytes()).hexdigest()!=expected_sha:
        raise ValueError(f"Target checksum differs from run summary: {target}")
    data = read_json(target)
    points = data["trajectory"]
    metadata = data["metadata"]
    if [point["freq_ghz"] for point in points] != freqs or any(
        metadata[key] != summary["provenance"][key] for key in ("pin_dbm", "vds", "vgs")
    ):
        raise ValueError(f"Target conditions do not match the growth run: {path}")
    expected_plane = "Tee11_before_stabilizer" if gate else "package_drain"
    if metadata["reference_plane"] != expected_plane:
        raise ValueError(f"Unexpected target reference plane: {path}")

    regions = []
    for column, point in enumerate(points):
        offset = 0
        if gate:
            # Move source-pull samples through the same series RC impedance as the growth evaluator.
            omega = 2 * math.pi * point["freq_ghz"] * 1e9
            offset = 1 / (1 / metadata["r_stab"] + 1j * omega * metadata["c_stab_pf"] * 1e-12)
        region = np.array([reflection(complex(sample["r"], sample["x"]) + offset)
                           for sample in point["region"]])
        for gamma, (_, points) in zip(steps[:, column], records):
            logged = points[column]["distance"]
            if not math.isclose(float(min(abs(gamma - region))), logged, abs_tol=1e-10):
                raise ValueError(f"Recomputed Smith distance differs from log for {path}")
        regions.append(region)
    return regions


def draw_panel(ax, steps, region, labels):
    all_points = np.r_[steps, region]
    xmid = (all_points.real.min() + all_points.real.max()) / 2
    ymid = (all_points.imag.min() + all_points.imag.max()) / 2
    radius = max(np.ptp(all_points.real), np.ptp(all_points.imag), 0.15) * 0.65
    ax.set(xlim=(xmid - radius, xmid + radius), ylim=(ymid - radius, ymid + radius),
           aspect="equal", xticks=[], yticks=[], facecolor="#fbfcfd")
    for spine in ax.spines.values():
        spine.set_color("#d8e0e7")
    theta = np.linspace(-np.pi, np.pi, 900)
    circle = np.exp(1j * theta)
    for resistance in (0, 0.1, 0.2, 0.3, 0.5, 0.7, 1, 2, 5):
        curve = (resistance + circle) / (1 + resistance)
        ax.plot(curve.real, curve.imag, color="#d6dde4", lw=0.6)
    resistance = np.r_[0, np.geomspace(1e-4, 1000, 1000)]
    for reactance in (0.1, 0.2, 0.3, 0.5, 0.7, 1, 2, 5):
        for sign in (-1, 1):
            curve = reflection(50 * (resistance + sign * 1j * reactance))
            ax.plot(curve.real, curve.imag, color="#e3e8ed", lw=0.55)
    ax.axhline(0, color="#adb8c3", lw=0.65)
    ax.scatter(region.real, region.imag, s=11, marker="s", facecolor=TARGET_COLOR,
               edgecolor="none", alpha=0.39, zorder=3)
    for index, (before, after) in enumerate(zip(steps, steps[1:]), start=1):
        if abs(after-before) <= 1e-10:
            continue
        color = COLORS[index % len(COLORS)]
        ax.annotate("", (after.real, after.imag), (before.real, before.imag),
                    arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.5,
                                "shrinkA": 1.2, "shrinkB": 1.8, "mutation_scale": 9}, zorder=4)
    groups = []
    for gamma, label in zip(steps, labels):
        coincident = next((entry for entry in groups if abs(entry[0]-gamma)<=1e-10),None)
        if coincident is None:
            groups.append((gamma,[label]))
        else:
            coincident[1].append(label)
    for index, (gamma, coincident) in enumerate(groups):
        color = COLORS[index % len(COLORS)]
        ax.scatter(gamma.real, gamma.imag, s=39 if index == len(steps) - 1 else 29,
                   facecolor=color if index else "white", edgecolor=color if not index else "white",
                   linewidth=0.9, zorder=5)
        # Small alternating offsets keep the round labels separate on short moves.
        offset = [(8, 8), (-7, -8), (-7, 8), (7, 8), (-8, -8)][index % 5]
        ax.annotate('/'.join(coincident), (gamma.real, gamma.imag), xytext=offset,
                    textcoords="offset points", color=color, fontsize=9, fontweight="bold",
                    ha="left" if offset[0] > 0 else "right", va="center", zorder=6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, default=RESULTS)
    directory = parser.parse_args().run_dir.resolve()
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    stages = [
        ("01_output_network", "output_summary.json", "z_actual",
         "core/broadband_zopt_trajectory.json", "输出匹配网络 · 漏端负载阻抗"),
        ("02_input_network", "input_summary.json", "z_source",
         "core/broadband_gate_z_trajectory.json", "输入匹配网络 · 稳定 RC 后的栅端源阻抗"),
    ]
    datasets = []
    for folder, name, key, target, title in stages:
        freqs, steps, records, summary, rounds = load_lineage(folder, name, key, directory)
        meta = summary.get('metadata',{})
        target = meta.get('target_path') or (meta.get('source_target_path') if key=='z_source' else None) or target
        targets = load_targets(target, freqs, steps, records, summary, gate=(key == "z_source"))
        datasets.append((freqs, steps, targets, title, summary["created_at"].split("T")[0], records, rounds))
    if datasets[0][0] != datasets[1][0]:
        raise ValueError("Input and output frequency grids differ")

    fig, axes = plt.subplots(2, len(freqs), figsize=(14.2, 6.6), squeeze=False)
    fig.subplots_adjust(left=0.035, right=0.98, top=0.815, bottom=0.14, hspace=0.36, wspace=0.13)
    fig.text(0.035, 0.94, "匹配网络逐轮生长的 Smith 圆图", fontsize=20, weight="bold", color="#182b42")
    dates = " / ".join(dict.fromkeys(str(dataset[4]) for dataset in datasets))
    fig.text(0.035, 0.893, f"{dates} 正式无源生长结果  ·  50 Ω 归一化  ·  各频点局部放大",
             fontsize=10.5, color="#526377")
    for row, (freqs, steps, targets, title, _, records, _) in enumerate(datasets):
        fig.text(0.035, (0.858, 0.473)[row], title, fontsize=11.5, weight="bold", color="#263e55")
        for col, (freq, region) in enumerate(zip(freqs, targets)):
            ax = axes[row, col]
            draw_panel(ax, steps[:, col], region, [label for label,_ in records])
            ax.set_title(f"{freq:.2f} GHz", fontsize=10, weight="bold", color="#263e55", pad=6)
    handles = [
        Line2D([], [], marker="s", color="none", markerfacecolor=TARGET_COLOR, markeredgecolor="none",
               label="牵引目标样本"),
        Line2D([], [], marker="o", color="none", markerfacecolor="white", markeredgecolor=COLORS[0],
               label="0  无源生长起点"),
        Line2D([], [], marker=">", color=COLORS[2], label="离散 ADS 阶段顺序  ·  共点以斜线合标"),
    ]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.068),
               ncol=3, frameon=False, fontsize=10)
    out_rounds, in_rounds = [dataset[-1] for dataset in datasets]
    fig.text(0.5, 0.035, f"沿最终保留网络的父路线取点 · 输出 {out_rounds} 轮 / 输入 {in_rounds} 轮",
             ha="center", fontsize=9.5, color="#526377")
    output = directory / "smith_growth_trajectory"
    for suffix in (".png", ".svg"):
        fig.savefig(output.with_suffix(suffix), dpi=240)
    plt.close(fig)
    print(output.with_suffix(".png"))


if __name__ == "__main__":
    main()
