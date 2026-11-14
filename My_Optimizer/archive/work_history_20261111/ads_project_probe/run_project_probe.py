import json, os, sys
root = r"D:\study\research\project\HFSS\Growable_Irregular_Network"
sys.path.insert(0, os.path.join(root, "My_Optimizer", "core"))
sys.path.insert(0, os.path.join(root, "My_Optimizer"))
from circuit_graph import create_3port_skeleton
from ads_simulator import ADSSimulator
from ads_hb_simulator import ADSHBSimulator
probe = os.path.join(root, "work", "ads_project_probe")
g = create_3port_skeleton()
report = {"probe_dir": probe, "graph": g.summary()}
sp = ADSSimulator(work_dir=probe, f_start_ghz=3.3, f_stop_ghz=3.3, f_step_ghz=0.1, target_band=(3.3,3.3), clean_temp=False)
spr = sp.simulate(g, run_id="project_sparam_probe")
report["sparam"] = {"success": spr.success, "error": spr.error_msg, "freq_count": len(spr.freqs_ghz), "freqs_ghz": spr.freqs_ghz[:3], "dataset_exists": os.path.exists(os.path.join(probe,"project_sparam_probe.net.ds"))}
hb = ADSHBSimulator(work_dir=probe, rf_freq_ghz=3.3, pin_start=30.0, pin_stop=30.0, pin_step=1.0, clean_temp=False)
hbnet = hb.build_hb_netlist_for_graph(g, run_id="project_hb_probe")
hbr = hb.simulate_netlist(hbnet, run_id="project_hb_probe")
report["hb"] = {"success": hbr.success, "error": hbr.error_msg, "pae": getattr(hbr,"pae",None), "pout_dbm": getattr(hbr,"pout_dbm",None), "dataset_exists": os.path.exists(os.path.join(probe,"project_hb_probe.ds"))}
with open(os.path.join(probe,"project_probe_report.json"),"w",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False,indent=2,default=str)
print(json.dumps(report,ensure_ascii=False,indent=2,default=str))
