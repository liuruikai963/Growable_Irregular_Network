"""One terminal HB coordinate sweep; all trial state is isolated until accepted."""
import copy
import time
import config
from network_contract import evaluation_key, evaluation_record, hb_better
from board_geometry import validate_geometry
from microstrip import parameter_bounds


def lamarckian_refine(graph, evaluate, base_result, *, role, run_id='hb_tune'):
    """Return best graph, matching result and trace. No solver/time budget outside 4N.

    Each +/- trial starts from the same coordinate anchor. No clipping, geometry
    backtracking, second round or passive-only acceptance. Solver errors propagate.
    """
    started=time.monotonic()
    best=graph.clone();result=copy.deepcopy(base_result)
    if not result.success or not getattr(result,'hb_metrics',None):
        raise ValueError('HB末调必须复用有效的完整基准评价')
    expected=evaluation_key(best,role,getattr(result,'cache_context',''))
    if expected!=result.evaluation_key:
        raise ValueError('HB末调基准网表或工况与指标不一致')
    if not all(step>0 for step in (config.HB_TUNE_W_STEP_MM,config.HB_TUNE_L_STEP_MM)):
        raise ValueError('HB微调步长必须为正')
    ids=[cid for cid,c in best.components.items() if c.comp_type=='TL' and not c.is_locked]
    report=dict(rounds=1,max_candidates=4*len(ids),evaluated=0,skipped=0,accepted=0,
                single_frequency_hb_calls=0,trace=[],before=evaluation_record(best,result,role),step_mm=dict(W=config.HB_TUNE_W_STEP_MM,L=config.HB_TUNE_L_STEP_MM))
    bounds={(cid,param):parameter_bounds(float(best.components[cid].params[param]),param)
            for cid in ids for param in ('W','L')}
    seen={expected}
    for cid in ids:
        for param,step in report['step_mm'].items():
            anchor=best.clone()
            for sign in (1,-1):
                trial=anchor.clone()
                trial.components[cid].params[param]=round(float(anchor.components[cid].params[param])+sign*step,6)
                event=dict(component=cid,param=param,delta_mm=sign*step)
                try:
                    low,high=bounds[cid,param]
                    if not low<=trial.components[cid].params[param]<=high:
                        raise ValueError('尺寸超出该段初值搜索窗口')
                    validate_geometry(trial,role)
                    key=evaluation_key(trial,role,getattr(result,'cache_context',''))
                except ValueError as exc:
                    report['skipped']+=1;event.update(accepted=False,reason='geometry: '+str(exc))
                    report['trace'].append(event);continue
                if key in seen:
                    report['skipped']+=1;event.update(accepted=False,reason='duplicate')
                    report['trace'].append(event);continue
                seen.add(key)
                candidate=evaluate(trial,f'{run_id}_{cid}_{param}_{sign:+d}')
                if not candidate.success:
                    raise RuntimeError('HB末调评价失败，暂停: '+candidate.error_msg)
                report['evaluated']+=1
                report['single_frequency_hb_calls']+=getattr(candidate,'hb_solver_calls',len(config.target_freqs()))
                if candidate.evaluation_key!=key:
                    raise ValueError('HB末调评价改变了候选网表或边界')
                accepted=hb_better(candidate.hb_metrics,result.hb_metrics)
                event.update(evaluation_record(trial,candidate,role),accepted=accepted,
                             reason='better HB rank' if accepted else 'retain best HB rank')
                report['trace'].append(event)
                if accepted:
                    best,result=trial,candidate;report['accepted']+=1
    report['after']=evaluation_record(best,result,role)
    report['elapsed_sec']=time.monotonic()-started
    report['stop_reason']='one_round_budget_completed'
    return best,result,report
