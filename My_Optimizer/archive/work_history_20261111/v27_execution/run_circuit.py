import sys,contextlib
from pathlib import Path
root=Path.cwd();sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
work=Path((root/'work/v27_execution/current.txt').read_text(encoding='utf-8'))
from pipeline_stage1_output import run_output_evolution
from pipeline_stage2_input import run_track_input_cascade
with (work/'stage1.log').open('w',encoding='utf-8',buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
 run_output_evolution(version='v27')
print('STAGE1_COMPLETE',flush=True)
with (work/'stage2.log').open('w',encoding='utf-8',buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
 run_track_input_cascade()
print('STAGE2_COMPLETE',flush=True)
