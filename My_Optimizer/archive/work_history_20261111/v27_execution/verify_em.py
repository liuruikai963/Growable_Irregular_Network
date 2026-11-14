import sys,subprocess,json
from pathlib import Path
root=Path.cwd();sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
import config
from pipeline_stage4_em_filleted import parse_output_netlist_geometry,generate_stepped_polygon,build_hfss_vbs_script
work=Path((root/'work/v27_execution/current.txt').read_text(encoding='utf-8'))/'em_probe';work.mkdir(exist_ok=True)
g=parse_output_netlist_geometry(str(root/'My_Optimizer/results/01_output_network/best_3port_circuit.net'))
pts,length,ws,we=generate_stepped_polygon(g['main_tls'])
build_hfss_vbs_script(g,pts,length,ws,we,str(work/'probe.vbs'),str(work/'probe.s3p'),str(work/'probe.aedt'),project_name='V27_EM_Probe')
print('EM_PROBE_START',flush=True)
p=subprocess.run([config.EM_EXE_PATH,'-RunScriptAndExit',str(work/'probe.vbs')],capture_output=True,text=True,timeout=1800)
(work/'solver.log').write_text(p.stdout+p.stderr,encoding='utf-8');(work/'report.json').write_text(json.dumps({'returncode':p.returncode,'s3p_exists':(work/'probe.s3p').exists(),'r_dc_ohm':g['r_dc_ohm']},indent=2),encoding='utf-8')
print('EM_PROBE_DONE',p.returncode,(work/'probe.s3p').exists(),flush=True)
