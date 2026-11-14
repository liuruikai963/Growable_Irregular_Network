"""Isolated ADS connection diagnostics; never changes licensing services or project results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from datetime import datetime

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "My_Optimizer"), str(ROOT / "My_Optimizer/core")]
from ads_simulator import ADSSimulator
from ads_hb_simulator import ADSHBSimulator
from circuit_graph import create_3port_skeleton

parser = argparse.ArgumentParser()
parser.add_argument("--label", required=True)
parser.add_argument("--explicit", action="store_true")
parser.add_argument("--sp-only", action="store_true")
parser.add_argument("--wrapper", action="store_true")
args = parser.parse_args()
directory = Path(__file__).parent / args.label
directory.mkdir(exist_ok=False)
report = {"time": datetime.now().astimezone().isoformat(), "explicit": args.explicit,
          "directory": str(directory), "ports": {}, "cases": {}}
for port in (1055, 27009, 11509):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            report["ports"][str(port)] = "connected"
    except OSError as exc:
        report["ports"][str(port)] = str(exc)

graph = create_3port_skeleton()
sp = ADSSimulator(work_dir=str(directory), f_start_ghz=3.3, f_stop_ghz=3.3,
                  f_step_ghz=0.1, target_band=(3.3, 3.3), clean_temp=False)
cases = [("sp", sp, sp.translator.generate_sparam_netlist(graph, out_dataset="sp"), "sp.net.ds")]
if not args.sp_only:
    hb = ADSHBSimulator(work_dir=str(directory), rf_freq_ghz=3.3,
                        pin_start=30, pin_stop=30, pin_step=1, clean_temp=False)
    cases.append(("hb", hb, hb.build_hb_netlist_for_graph(graph, run_id="hb"), "hb.ds"))

for name, simulator, netlist, dataset_name in cases:
    environment = simulator.env.copy()
    if args.explicit:
        environment["LM_LICENSE_FILE"] = "27009@127.0.0.1"
        environment["ADS_LICENSE_FILE"] = "27009@127.0.0.1"
    (directory / f"{name}.net").write_text(netlist, encoding="utf-8")
    item = {"netlist_sha256": hashlib.sha256(netlist.encode()).hexdigest(),
            "license_environment": {k: v for k, v in environment.items() if "LICENSE" in k.upper()}}
    if args.wrapper:
        simulator.env = environment
        parsed = (simulator.simulate(graph, run_id=name) if name == "sp"
                  else simulator.simulate_netlist(netlist, run_id=name))
        item.update(success=parsed.success, error=parsed.error_msg)
        if name == "sp":
            item.update(freqs_ghz=parsed.freqs_ghz, s11_db=parsed.s11_db, s21_db=parsed.s21_db)
        else:
            item.update(pae_percent=parsed.pae_percent, pout_dbm=parsed.pout_dbm)
        report["cases"][name] = item
        continue
    try:
        result = subprocess.run([simulator.sim_exe, f"{name}.net"], cwd=directory,
                                env=environment, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=40,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        item["exit_code"] = result.returncode
        (directory / f"{name}.stdout.log").write_text(result.stdout, encoding="utf-8")
        (directory / f"{name}.stderr.log").write_text(result.stderr, encoding="utf-8")
        item["error_tail"] = (result.stderr or result.stdout)[-1800:] if result.returncode else ""
        dataset = directory / dataset_name
        item["dataset_bytes"] = dataset.stat().st_size if dataset.exists() else 0
        if result.returncode == 0 and dataset.exists():
            dump = subprocess.run([simulator.dsdump_exe, dataset_name], cwd=directory,
                                  env=environment, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=15,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            item["dsdump_exit_code"] = dump.returncode
            (directory / f"{name}.dsdump.txt").write_text(dump.stdout, encoding="utf-8")
            if name == "hb" and dump.returncode == 0:
                parsed = simulator._parse_hb_dsdump(dump.stdout, run_id="hb")
                item["parsed_success"] = parsed.success
                item["pae_percent"] = parsed.pae_percent
                item["pout_dbm"] = parsed.pout_dbm
                item["parse_error"] = parsed.error_msg
    except subprocess.TimeoutExpired as exc:
        item["timeout"] = str(exc)
    report["cases"][name] = item

(directory / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
