"""Isolated HFSS validation of the six optimized microstrips; lumps stay in ADS."""
import hashlib
import json
import math
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT/'My_Optimizer'), str(ROOT/'My_Optimizer/core')]
import config
from shapely.geometry import box
from shapely.ops import unary_union
from network_contract import graph_from_netlist, band_average
from board_geometry import render_joint_layouts
from pipeline_stage4_em_filleted import write_hfss_script, validate_touchstone, board_hb_netlist
from ads_hb_simulator import ADSHBSimulator
import license_manager
import run as experiment

EM = HERE/'hfss_validation'
EM.mkdir(exist_ok=True)
IP = HERE/'results/best_in.net'
OP = HERE/'results/best_out.net'


def save(name, value):
    (EM/name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def wire_board():
    """MLIN lengths are measured from MTEE faces; no invented lumped-device pads."""
    networks = []
    x0 = 0.0
    for role, path in [('in', IP), ('out', OP)]:
        graph = graph_from_netlist(path.read_text(encoding='utf-8'), role)
        a, b, bias = [graph.components[c].params for c in ('TL_main_1','TL_main_2','TL_bias')]
        if sum(c.comp_type=='TL' for c in graph.components.values()) != 3:
            raise ValueError('Expected exactly two trunks and one bias TL per network')
        main1 = graph.comp_to_nets['TL_main_1']
        main2 = graph.comp_to_nets['TL_main_2']
        bns = graph.comp_to_nets['TL_bias']
        if role == 'in':
            start, tap, stop = main1[0], main2[1], main2[1]
            xtap = x0+a['L']+b['L']
            xend = xtap+bias['W']/2
            polys = [box(x0,-a['W']/2,x0+a['L'],a['W']/2),
                     box(x0+a['L'],-b['W']/2,xtap,b['W']/2)]
            port_data = [(start,x0,0,a['W'],'X'),(stop,xend,0,b['W'],'X')]
            labels = [dict(name='TL_main_1',x=x0+a['L']/2,y=0,w=a['W'],l=a['L']),
                      dict(name='TL_main_2',x=x0+a['L']+b['L']/2,y=0,w=b['W'],l=b['L']-bias['W']/2)]
            tw = b['W']
        else:
            start, tap, stop = main1[0], main1[0], main2[1]
            xtap = x0+bias['W']/2
            mid = xtap+a['L']
            xend = mid+b['L']
            polys = [box(xtap,-a['W']/2,mid,a['W']/2),box(mid,-b['W']/2,xend,b['W']/2)]
            port_data = [(start,x0,0,a['W'],'X'),(stop,xend,0,b['W'],'X')]
            labels = [dict(name='TL_main_1',x=(xtap+mid)/2,y=0,w=a['W'],l=a['L']-bias['W']/2),
                      dict(name='TL_main_2',x=(mid+xend)/2,y=0,w=b['W'],l=b['L'])]
            tw = a['W']
        bstop = next(n for n in bns if n != tap)
        yend = tw/2+bias['L']
        polys += [box(xtap-bias['W']/2,-tw/2,xtap+bias['W']/2,tw/2),
                  box(xtap-bias['W']/2,tw/2,xtap+bias['W']/2,yend)]
        copper = unary_union(polys)
        if copper.geom_type != 'Polygon' or not copper.is_valid:
            raise ValueError(f'{role}: disconnected or invalid microstrip copper')
        port_data.append((bstop,xtap,yend,bias['W'],'Y'))
        labels.append(dict(name='TL_bias',x=xtap,y=(tw/2+yend)/2,w=bias['W'],l=bias['L']))
        ports = [dict(net=n,x=x,y=y,width=w,axis=axis) for n,x,y,w,axis in port_data]
        networks.append(dict(role=role,graph=graph,polygons=[copper],ports=ports,ground_pads=[],labels=labels))
        x0 = xend+config.EM_DEVICE_GAP_MM
    polys = [p for n in networks for p in n['polygons']]
    return dict(networks=networks,polygons=polys,bounds=unary_union(polys).bounds)


def prepare_script(board, folder):
    script, snp = write_hfss_script(board, folder)
    text = script.read_text(encoding='utf-8').replace('oDesktop.RestoreWindow()','')
    text = text.replace('convergence.csv', 'convergence.conv')
    # Persist script progress and AEDT exceptions; the executable exit code alone is insufficient.
    prefix = 'import time,traceback\nPROGRESS_PATH='+repr(str(folder/'progress.log'))+'''\n
def mark(message):
    with open(PROGRESS_PATH,"a") as output: output.write(time.strftime("%Y-%m-%d %H:%M:%S")+" "+message+"\\n")
'''
    for anchor, message in [('project=oDesktop.NewProject()', 'Desktop initialized'),
            ('for index,points in enumerate', 'Substrate/ground created'),
            ('for index,p in enumerate', 'Copper created; assigning ports'),
            ('analysis=design.GetModule', 'Ports created; configuring solver'),
            ('design.Analyze("Setup1")', 'Solving Setup1'),
            ('design.ExportConvergence(', 'Analysis returned; exporting convergence'),
            ('design.GetModule("Solutions").ExportNetworkData', 'Exporting Touchstone')]:
        line_start = text.rfind('\n', 0, text.index(anchor))+1
        text = text[:line_start]+f'mark({message!r})\n'+text[line_start:]
    text = prefix+'\ntry:\n'+''.join('    '+line+'\n' for line in text.splitlines())+'''    mark("COMPLETE")
except Exception:
    mark("ERROR: "+traceback.format_exc())
    raise
'''
    script.write_text('# -*- coding: utf-8 -*-\n'+text, encoding='utf-8')
    return script,snp


def solve_hfss(board):
    attempt=EM/datetime.now().strftime('hfss_%Y%m%d_%H%M%S')
    script,snp=prepare_script(board,attempt)
    save('status.json',dict(state='HFSS_RUNNING',folder=str(attempt),script=str(script)))
    command=[config.EM_EXE_PATH,'-features=beta','-ng','-RunScriptAndExit',str(script)]
    print('HFSS command:',command,flush=True)
    started=time.monotonic()
    with (attempt/'launcher.log').open('w',encoding='utf-8') as stream:
        proc=subprocess.Popen(command,cwd=attempt,stdout=stream,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        while proc.poll() is None:
            if time.monotonic()-started>config.EM_TIMEOUT_SECONDS:
                proc.kill();proc.wait();raise TimeoutError('HFSS time limit reached; retained project/logs')
            time.sleep(15)
            progress=attempt/'progress.log'
            last=progress.read_text(encoding='utf-8',errors='replace').splitlines()[-1:] if progress.exists() else ['Waiting for AEDT script initialization']
            print(f'HFSS elapsed {time.monotonic()-started:.0f}s: {last[0]}',flush=True)
    if proc.returncode or not snp.is_file():
        raise RuntimeError(f'HFSS exit={proc.returncode}, Touchstone exists={snp.exists()}; logs={attempt}')
    qc=validate_touchstone(snp,6)
    conv=next((attempt/name for name in ('convergence.conv','convergence.csv') if (attempt/name).is_file()),attempt/'convergence.conv')
    if not conv.is_file():raise RuntimeError('HFSS exported no convergence evidence')
    save('hfss_qc.json',dict(**qc,convergence_file=str(conv),solver_folder=str(attempt)))
    return snp,attempt,qc


def review_convergence(folder):
    records=[]
    for path in (folder/'Full_PA_Board.aedtresults').rglob('*.EMConvData'):
        text=path.read_text(encoding='utf-8',errors='replace')
        if "'ConvInfo'" not in text:continue
        values=[float(v) for v in re.findall(r'MaxMagDeltaS\(([^,]+),',text)]
        records.append(dict(file=str(path),converged='IsConverged=true' in text,
            delta_s_last=values[-1] if values else None,delta_s_history=values))
    if not records or not all(r['converged'] and r['delta_s_last'] is not None and
            r['delta_s_last']<=config.EM_MAX_DELTA_S for r in records):
        save('mesh_convergence.json',dict(valid=False,records=records))
        raise RuntimeError('HFSS native convergence record has not confirmed mesh convergence')
    result=dict(valid=True,records=records)
    save('mesh_convergence.json',result)
    return result


def validate_ads(board,snp,folder,qc):
    mesh=review_convergence(folder)
    work=EM/'ads_runs';work.mkdir(exist_ok=True)
    experiment.WORK=work
    license_manager.FAILURE_PATH=EM/'ads_license_failure.json'
    sim=ADSHBSimulator(ads_root=config.ADS_ROOT,cgh40_lib_path=config.CGH40_LIB_PATH,
        work_dir=str(work),pin_start=config.PIN_DBM,pin_stop=config.PIN_DBM,clean_temp=False)
    points=[];contract=None
    for freq in config.target_freqs():
        run_id=f'em_{freq:.6f}'
        net,contract=board_hb_netlist(sim,board,snp,IP,OP,freq)
        # ADS 2020 DC_Block/DC_Feed symbols both netlist to the official Short primitive.
        net=re.sub(r'^(?:DC_Block|DC_Feed):', 'Short:', net, flags=re.M)
        net=re.sub(r'FundOversample=\d+', 'FundOversample=1', net)
        net=re.sub(r'TopDesignName="[^"]+"',f'TopDesignName="{run_id}"',net)
        dump=experiment.run_ads(sim,net,run_id)
        result=sim._parse_hb_dsdump(dump,run_id)
        if not result.success or len(result.pin_dbm)!=1 or abs(result.pin_dbm[0]-config.PIN_DBM)>1e-8:
            raise RuntimeError(f'EM+ADS HB invalid at {freq} GHz: {result.error_msg}')
        pout=result.pout_at_33;pae=result.pae_at_33;pdc=result.pdc_at_33
        if not all(math.isfinite(v) for v in (pout,pae,pdc)) or pdc<=0 or not 0<=pae<=100:
            raise RuntimeError(f'EM+HB nonphysical metrics at {freq} GHz')
        power=10**((pout-30)/10)
        point=dict(freq_ghz=freq,pin_available_dbm=config.PIN_DBM,pin_delivered_w=power-pae*pdc/100,
            pae_percent=pae,pae_available_percent=100*(power-10**((config.PIN_DBM-30)/10))/pdc,
            pout_dbm=pout,gain_db=pout-config.PIN_DBM,pdc_w=pdc,de_percent=100*power/pdc)
        points.append(point)
        save('ads_points.json',points)
        print(f'EM+HB {freq:.2f} GHz: PAE={pae:.2f}% Pout={pout:.3f} dBm Gain={pout-config.PIN_DBM:.3f} dB',flush=True)
    save('port_dc_contract.json',contract)
    original=json.loads((HERE/'results/summary.json').read_text(encoding='utf-8'))['final_verification']
    fs=list(config.target_freqs())
    summary=dict(state='DONE',scope='six microstrips and real tees; ideal ADS lumped devices, no component pads',
        corner_style='stepped',hb_fund_oversample=1,sparameter_file=str(snp),hfss_qc=qc,mesh=mesh,points=points,
        pae_weighted=band_average(fs,[p['pae_percent'] for p in points]),pae_min=min(p['pae_percent'] for p in points),
        pout_min=min(p['pout_dbm'] for p in points),gain_min=min(p['gain_db'] for p in points),
        original_ads=original,input_sha256=hashlib.sha256(IP.read_bytes()).hexdigest(),
        output_sha256=hashlib.sha256(OP.read_bytes()).hexdigest())
    summary['passes_power_gain']=summary['pout_min']>=config.POUT_MIN_FLOOR and summary['gain_min']>=config.MIN_GAIN_REQUIRED_DB
    summary['pae_delta_pp']=summary['pae_weighted']-original['pae_weighted']
    save('summary.json',summary)
    save('status.json',dict(state='DONE',sparameter_file=str(snp),pae_weighted=summary['pae_weighted'],
        pae_min=summary['pae_min'],pout_min=summary['pout_min'],pae_delta_pp=summary['pae_delta_pp'],
        passes_power_gain=summary['passes_power_gain']))
    print('DONE:',{k:summary[k] for k in ('pae_weighted','pae_min','pout_min','pae_delta_pp')},flush=True)


def main():
    if not IP.is_file() or not OP.is_file():raise FileNotFoundError('Missing optimized networks')
    baseline=json.loads((HERE/'results/summary.json').read_text(encoding='utf-8'))
    if baseline['state']!='DONE':raise RuntimeError('CMA result is not complete')
    board=wire_board()
    render_joint_layouts(IP,OP,EM,board)
    save('manifest.json',dict(scope='six optimized MLINs and physical T junctions; no component pads/SMA/internal package',
        corner_style='stepped',hfss_version=config.EM_VERSION,pin_dbm=config.PIN_DBM,
        input_sha256=hashlib.sha256(IP.read_bytes()).hexdigest(),output_sha256=hashlib.sha256(OP.read_bytes()).hexdigest(),
        ports=[dict(role=n['role'],**p) for n in board['networks'] for p in n['ports']],
        lumped_elements='unchanged ADS capacitors and stability RC',
        bias_boundary='same ideal voltage-source RF short at feed terminals as original ADS baseline'))
    if '--reuse-hfss' in sys.argv:
        folder=Path(sys.argv[sys.argv.index('--reuse-hfss')+1])
        snp=folder/'Full_PA_Board.s6p'
        qc=validate_touchstone(snp,6)
    else:
        snp,folder,qc=solve_hfss(board)
    save('hfss_qc.json',dict(**qc,solver_folder=str(folder)))
    print('HFSS sweep exported:',snp,flush=True)
    validate_ads(board,snp,folder,qc)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        save('status.json',dict(state='PAUSED_ERROR',error_type=type(exc).__name__,error=str(exc)))
        (EM/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
        print('PAUSED:',type(exc).__name__,str(exc),flush=True)
        raise
