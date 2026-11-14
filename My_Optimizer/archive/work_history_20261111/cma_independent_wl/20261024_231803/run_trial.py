import sys,json,time,traceback
from pathlib import Path
FOLDER=Path(__file__).resolve().parent
ROOT=FOLDER.parents[2]
sys.path[:0]=[str(ROOT/'My_Optimizer'),str(ROOT/'My_Optimizer/core')]
import config
from pipeline_stage3_joint import run_track_a_cmaes
start=time.time()
try:
    result=run_track_a_cmaes(str(FOLDER/'frozen_input.net'),str(FOLDER/'frozen_output.net'),str(FOLDER/'cma_runs'),max_iters=config.CO_TUNE_CMAES_MAX_ITERS)
    payload=dict(state='COMPLETED',scope='stage3_independent_WL_frozen_upstream',result=result,elapsed_sec=time.time()-start)
    (FOLDER/'trial_result.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf8')
except BaseException as exc:
    (FOLDER/'trial_result.json').write_text(json.dumps(dict(state='PAUSED',error_type=type(exc).__name__,error=str(exc),elapsed_sec=time.time()-start),ensure_ascii=False,indent=2),encoding='utf8')
    traceback.print_exc()
    sys.exit(1)
