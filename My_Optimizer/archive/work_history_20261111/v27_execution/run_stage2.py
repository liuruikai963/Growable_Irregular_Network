import sys,contextlib
from pathlib import Path
root=Path.cwd();sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
from pipeline_stage2_input import run_track_input_cascade
w=Path((root/'work/v27_execution/current.txt').read_text(encoding='utf-8'))
with (w/'stage2_retry.log').open('w',encoding='utf-8',buffering=1) as f,contextlib.redirect_stdout(f),contextlib.redirect_stderr(f):run_track_input_cascade()
print('STAGE2_COMPLETE',flush=True)
