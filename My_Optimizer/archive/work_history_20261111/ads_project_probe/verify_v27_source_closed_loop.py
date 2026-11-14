import sys,json
from pathlib import Path
root=Path.cwd();sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
from circuit_graph import create_3port_input_skeleton
from srft_synthesizer import tune_input_to_source_regions
from gate_target_guard import extract_gate_z_trajectory
from pipeline_stage2_input import _evaluate_input_graph_hb,_rank_input_candidate_hb
from datetime import datetime
work=root/'work/ads_project_probe'/datetime.now().strftime('v27_source_closed_loop_%Y%m%d_%H%M%S');work.mkdir()
out=str(root/'My_Optimizer/results/01_output_network/best_3port_circuit.net')
source=extract_gate_z_trajectory(out_net_path=out)
g=create_3port_input_skeleton()
base=_evaluate_input_graph_hb(g,out,'v27_source_baseline_seed')
base_rank,base_metrics=_rank_input_candidate_hb(base)
fit=tune_input_to_source_regions(g,source)
trial=_evaluate_input_graph_hb(g,out,'v27_source_fitted_seed')
rank,metrics=_rank_input_candidate_hb(trial)
report={'source_pull_metadata':source['metadata'],'baseline_hb':base,'baseline_rank':base_rank,'baseline_metrics':base_metrics,'fit':fit,'candidate_hb':trial,'candidate_rank':rank,'candidate_metrics':metrics,'accept_candidate':rank<base_rank,'candidate_dimensions':{key:comp.params for key,comp in g.components.items() if comp.comp_type=='TL'}}
(work/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'path':str(work/'report.json'),'fit':fit,'baseline':base_metrics,'candidate':metrics,'accept':rank<base_rank},ensure_ascii=False),flush=True)
