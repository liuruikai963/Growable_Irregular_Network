"""阶段四：输入、输出各自三端口 HFSS + ADS/HB。
固定骨架与 W/L，只做一次终验；直流由实际铜箔连通和铜阻提供，不补造零频 S 参数。
"""
import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'core'))
import config
from board_geometry import network_layout,apply_board_fillets,validate_port_contacts
from network_contract import port_net,band_average
from ads_hb_simulator import ADSHBSimulator
from license_manager import ensure_license
from version_manager import atomic_write_json
from dual_em import input_board, dual_hb_netlist


def write_hfss_script(board,folder,reuse=False,adaptive_frequency=None):
    """使用 AEDT 内置 IronPython，全部对象、端口和参考面由同一几何定义派生。"""
    for net in board['networks']: validate_port_contacts(net)
    folder=Path(folder).resolve();folder.mkdir(parents=True,exist_ok=True)
    nports=sum(len(n['ports']) for n in board['networks'])
    name=board.get('name','Full_PA_Board')
    snp=folder/f'{name}.s{nports}p'
    data={'polygons':[list(p.exterior.coords) for p in board['polygons']],
        'holes':[[list(h.coords) for h in p.interiors] for p in board['polygons']],
        'ports':[p for n in board['networks'] for p in n['ports']],
        'bounds':list(board['bounds']),'ground_pads':[p for n in board['networks'] for p in n['ground_pads']]}
    data_path=folder/'board_geometry.json';geometry=json.dumps(data,indent=2)
    script=r'''import ScriptEnv,json,time
model_started=time.time()
ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")
oDesktop.RestoreWindow()
project=oDesktop.NewProject()
project.InsertDesign("HFSS",PROJECT_NAME,"DrivenModal","")
design=project.SetActiveDesign(PROJECT_NAME)
editor=design.SetActiveEditor("3D Modeler")
editor.SetModelUnits(["NAME:Units Parameter","Units:=","mm","Rescale:=",False])
bound=design.GetModule("BoundarySetup")
material=project.GetDefinitionManager()
material.AddMaterial(["NAME:BoardSubstrate","CoordinateSystemType:=","Cartesian","BulkOrSurfaceType:=",1,
    ["NAME:PhysicsTypes","set:=",["Electromagnetic"]],"permittivity:=",str(ER),"dielectric_loss_tangent:=",str(TAND)])
with open(DATA_PATH) as handle: data=json.load(handle)
x0,y0,x1,y1=data["bounds"]
x0-=MARGIN;y0-=MARGIN;x1+=MARGIN;y1+=MARGIN

def attrs(name,mat,solve):
    return ["NAME:Attributes","Name:=",name,"MaterialValue:=",'"'+mat+'"',"SolveInside:=",solve]
def box(name,x,y,z,dx,dy,dz,mat):
    editor.CreateBox(["NAME:BoxParameters","XPosition:=",str(x)+"mm","YPosition:=",str(y)+"mm","ZPosition:=",str(z)+"mm",
        "XSize:=",str(dx)+"mm","YSize:=",str(dy)+"mm","ZSize:=",str(dz)+"mm"],attrs(name,mat,True))
def rectangle(name,x,y,z,w,h,axis,mat="vacuum"):
    editor.CreateRectangle(["NAME:RectangleParameters","IsCovered:=",True,"XStart:=",str(x)+"mm","YStart:=",str(y)+"mm",
        "ZStart:=",str(z)+"mm","Width:=",str(w)+"mm","Height:=",str(h)+"mm","WhichAxis:=",axis],attrs(name,mat,mat in ("vacuum","air")))
def conductor(name):
    bound.AssignFiniteCond(["NAME:Cond_"+name,"Objects:=",[name],"UseMaterial:=",False,"Conductivity:=",str(COND),
        "Permeability:=","1","UseThickness:=",True,"Thickness:=",str(T)+"mm","Roughness:=","0um","InfGroundPlane:=",False])
box("Substrate",x0,y0,0,x1-x0,y1-y0,H,"BoardSubstrate")
rectangle("Ground",x0,y0,0,x1-x0,y1-y0,"Z","copper");conductor("Ground")
def polygon(name,points):
    # 闭合多边形的末点等于首点；HFSS closed polyline 自动封闭。
    points=points if points[-1]==points[0] else points+[points[0]]
    p=["NAME:PolylinePoints"]
    for x,y in points: p.append(["NAME:PLPoint","X:=",str(x)+"mm","Y:=",str(y)+"mm","Z:=",str(H)+"mm"])
    seg=["NAME:PolylineSegments"]
    for k in range(len(points)-1): seg.append(["NAME:PLSegment","SegmentType:=","Line","StartIndex:=",k,"NoOfPoints:=",2])
    editor.CreatePolyline(["NAME:PolylineParameters","IsPolylineCovered:=",True,"IsPolylineClosed:=",True,p,seg],attrs(name,"copper",False))
for index,points in enumerate(data["polygons"]):
    name="Copper_"+str(index)
    polygon(name,points)
    tools=[]
    for k,hole in enumerate(data['holes'][index]):
        tool='Void_'+str(index)+'_'+str(k);polygon(tool,hole);tools.append(tool)
    if tools:
        editor.Subtract(['NAME:Selections','Blank Parts:=',name,'Tool Parts:=',','.join(tools)],
            ['NAME:SubtractParameters','KeepOriginals:=',False])
    conductor(name)
for index,pad in enumerate(data["ground_pads"]):
    name="GroundPad_"+str(index)
    rectangle(name,pad["x"]-pad["width"]/2,pad["y"]-pad["length"]/2,H,pad["width"],pad["length"],"Z","copper");conductor(name)
    editor.CreateCylinder(["NAME:CylinderParameters","XCenter:=",str(pad["x"])+"mm","YCenter:=",str(pad["y"])+"mm",
        "ZCenter:=","0mm","Radius:=",str(min(pad["width"],pad["length"])/4)+"mm","Height:=",str(H)+"mm",
        "WhichAxis:=","Z","NumSides:=","0"],attrs("GroundVia_"+str(index),"copper",False))
for index,p in enumerate(data["ports"]):
    name="PortSheet_"+str(index+1);x=p["x"];y=p["y"];w=p["width"]
    if p["axis"]=="X": rectangle(name,x,y-w/2,0,w,H,"X")
    else: rectangle(name,x-w/2,y,0,H,w,"Y")
    bound.AssignLumpedPort(["NAME:P"+str(index+1),"Objects:=",[name],"RenormalizeAllTerminals:=",True,
        "DoDeembed:=",False,["NAME:Modes",["NAME:Mode1","ModeNum:=",1,"UseIntLine:=",True,
        ["NAME:IntLine","Start:=",[str(x)+"mm",str(y)+"mm","0mm"],"End:=",[str(x)+"mm",str(y)+"mm",str(H)+"mm"],
        "Coordinate System:=","Global"],"AlignmentGroup:=",0,"CharImp:=","Zpi","RenormImp:=","50ohm"]],
        "ShowReporterFilter:=",False,"ReporterFilter:=",[True],"Impedance:=","50ohm"])
box("Air",x0-AIR,y0-AIR,-AIR,x1-x0+2*AIR,y1-y0+2*AIR,H+2*AIR,"air")
bound.AssignRadiation(["NAME:Radiation","Objects:=",["Air"]])
analysis=design.GetModule("AnalysisSetup")
analysis.InsertSetup("HfssDriven",["NAME:Setup1","Frequency:=",str(FSETUP)+"GHz","MaxDeltaS:=",DELTA,
    "MaximumPasses:=",PASSES,"MinimumPasses:=",2,"MinimumConvergedPasses:=",CONVERGED_PASSES])
analysis.InsertFrequencySweep("Setup1",["NAME:Sweep1","IsEnabled:=",True,"Type:=","Interpolating",
    "RangeType:=","LinearStep","RangeStart:=",str(FMIN)+"GHz","RangeEnd:=",str(FMAX)+"GHz",
    "RangeStep:=",str(FSTEP)+"GHz","SaveFields:=",False,"InterpTolerance:=",INTERP_TOL,"InterpMaxSolns:=",500])
project.SaveAs(PROJECT_PATH,True)
design.Analyze("Setup1")
design.ExportConvergence("Setup1","",CONVERGENCE_PATH)
design.GetModule("Solutions").ExportNetworkData("",["Setup1:Sweep1"],3,SNP_PATH,["All"],True,50,"S",-1,0,15,True,False,False)
project.Save()
'''
    constants=dict(ER=config.SUB_ER,TAND=config.SUB_TAND,H=config.SUB_H_MM,T=config.COPPER_T_MM,
        COND=config.COPPER_COND,MARGIN=config.EM_SUBSTRATE_MARGIN_MM,AIR=max(config.EM_AIRBOX_HEIGHT_MM,299.792458/config.TARGET_BAND[0]/4),
        FMIN=config.TARGET_BAND[0],FMAX=config.EM_HB_ORDER*config.TARGET_BAND[1],FSTEP=config.F_STEP,
        FSETUP=adaptive_frequency if adaptive_frequency is not None else min(
            max(config.EM_ADAPTIVE_FREQUENCY_GHZ,config.TARGET_BAND[0]),config.EM_HB_ORDER*config.TARGET_BAND[1]),
        DELTA=config.EM_MAX_DELTA_S,PASSES=config.EM_MAX_PASSES,DATA_PATH=str(data_path),
        CONVERGED_PASSES=config.EM_MIN_CONVERGED_PASSES,INTERP_TOL=config.EM_INTERPOLATION_TOLERANCE_PERCENT,
        TIMING_PATH=str(folder/'hfss_timings.json'),
        PROJECT_NAME=name,PROJECT_PATH=str(folder/(name+'.aedt')),CONVERGENCE_PATH=str(folder/'convergence.csv'),SNP_PATH=str(snp))
    path=folder/('solve_output_3port.py' if name!='Full_PA_Board' else 'solve_full_board.py')
    content='# -*- coding: utf-8 -*-\n'+''.join(k+'='+repr(v)+'\n' for k,v in constants.items())+script
    if reuse:
        if not path.is_file() or not data_path.is_file() or not snp.is_file():
            raise FileNotFoundError('复用工程缺少脚本、几何或S参数')
        if path.read_text(encoding='utf8')!=content or json.loads(data_path.read_text(encoding='utf8'))!=json.loads(geometry):
            raise ValueError('复用工程与当前几何/频率/求解设置不一致，禁止沿用旧EM')
    else:
        data_path.write_text(geometry,encoding='utf8');path.write_text(content,encoding='utf8')
    return path,snp


def validate_touchstone(path,nports):
    """只接受真实导出数据；核对全谐波覆盖、被动性和互易性。"""
    fmt='MA';scale=1e9;tokens=[]
    for raw in Path(path).read_text(errors='replace').splitlines():
        line=raw.split('!')[0].strip()
        if not line: continue
        if line.startswith('#'):
            header=line.upper().split();scale={'HZ':1,'KHZ':1e3,'MHZ':1e6,'GHZ':1e9}[header[1]];fmt=header[3];continue
        if line.startswith('['): raise ValueError('需要Touchstone 1.x完整矩阵导出')
        tokens.extend(float(x.replace('D','E')) for x in line.split())
    size=1+2*nports*nports
    if not tokens or len(tokens)%size: raise ValueError('S参数数据不完整')
    data=np.array(tokens).reshape(-1,size);f=data[:,0]*scale/1e9
    if f[0]>config.TARGET_BAND[0]+1e-8 or f[-1]<config.EM_HB_ORDER*config.TARGET_BAND[1]-1e-8:
        raise ValueError('EM数据未覆盖全部HB谐波')
    if np.max(np.diff(f))>config.F_STEP*1.01: raise ValueError('EM扫频密度不足')
    if np.any(np.diff(f)<=0) or not np.isfinite(data).all(): raise ValueError('EM频率或数值无效')
    a=data[:,1::2];b=data[:,2::2]
    z=a+1j*b if fmt=='RI' else (10**(a/20) if fmt=='DB' else a)*np.exp(1j*np.deg2rad(b))
    matrices=z.reshape(-1,nports,nports)
    max_sv=float(np.max(np.linalg.svd(matrices,compute_uv=False)))
    reciprocity=float(np.max(np.abs(matrices-matrices.transpose(0,2,1))))
    if max_sv>1+2*config.EM_MAX_DELTA_S or reciprocity>2*config.EM_MAX_DELTA_S:
        raise ValueError(f'EM被动性/互易性校验失败 sv={max_sv}, reciprocity={reciprocity}')
    return dict(freq_min_ghz=float(f[0]),freq_max_ghz=float(f[-1]),points=len(f),max_singular_value=max_sv,reciprocity_error=reciprocity)


def board_hb_netlist(sim,board,snp,input_path,output_path,freq,run_id='dual_net_hb'):
    text=sim.build_dual_network_hb_netlist(str(input_path),str(output_path),run_id=run_id,rf_freq_ghz=freq)
    # 仅替换EM覆盖网络的分布元件；原输入网和外置器件逐行保留。
    roles='|'.join('IN' if net['role']=='in' else 'OUT' for net in board['networks'])
    text='\n'.join(line for line in text.splitlines() if not re.match(rf'^(MLIN|MSTEP|MTEE(?:_ADS)?|MSCROSS|MCROSO):(?:{roles})_',line))
    ports=[];extra=[];mapping={};dc_edges=[]
    for net in board['networks']:
        graph=net['graph'];role=net['role'];prefix='IN' if role=='in' else 'OUT'
        ids={port_net(graph,'source' if role=='in' else 'drain'):'N_in_mat' if role=='in' else 'N_drain',
             port_net(graph,'gate' if role=='in' else 'rf'):'N_gate' if role=='in' else 'N_rf_out',
             port_net(graph,'bias'):'N_gbias_far' if role=='in' else 'N_vdd_feed'}
        def node(n): return '0' if n=='0' else ids.get(n,prefix+'_'+n)
        for p in net['ports']:
            k=len(ports)+1;em=f'EM{k}';ports.append(em);mapping[str(k)]=dict(role=role,net=p['net'],ads_node=node(p['net']),**{x:p[x] for x in ('x','y','axis','width')})
            # ADS 2020 的 DC_Block / DC_Feed 符号实际使用 Short 的频率模式。
            extra.extend([f'Short:EM_RF_{k} {node(p["net"])} {em} Mode=1',f'R:EM_DC_REF_{k} {em} 0 R=1e12'])
        for cid,c in graph.components.items():
            ns=graph.comp_to_nets[cid]
            if c.comp_type=='TL':
                resistance=c.params['L']*1e-3/(config.COPPER_COND*c.params['W']*1e-3*config.COPPER_T_MM*1e-3)
                name=prefix+'_'+cid;mid='DCMID_'+name
                extra.extend([f'R:DC_R_{name} {node(ns[0])} {mid} R={resistance:.12g}',
                    f'Short:EM_DC_{name} {mid} {node(ns[1])} Mode=-1'])
                dc_edges.append([node(ns[0]),node(ns[1]),resistance])
    n=len(ports);snp_path=str(snp).replace('\\','/')
    extra.insert(0,f'#uselib "ckt", "S{n}P"\n"S{n}P":BOARD {" ".join(ports)} 0 File="{snp_path}" Type="touchstone"')
    return text+'\n'+'\n'.join(extra)+'\n',dict(ports=mapping,dc_edges=dc_edges,
        rf_dc_separation='ADS_Short_Mode_1_RF_and_Mode_minus1_DC_with_copper_resistance',dc_regularization_ohm=1e12)


def stage4_fingerprint(input_path,output_path):
    keys=('TARGET_BAND','TARGET_FREQ_COUNT','PIN_DBM','VDS_VOLTAGE','VGS_VOLTAGE','HB_ORDER',
        'HB_FUND_OVERSAMPLE','SUB_ER','SUB_H_MM','SUB_TAND','COPPER_T_MM','COPPER_COND',
        'CORNER_STYLE','FILLET_RADIUS_MAIN_MAX_MM','FILLET_RADIUS_BRANCH_MAX_MM',
        'EM_SUBSTRATE_MARGIN_MM','EM_AIRBOX_HEIGHT_MM','EM_PAD_WIDTH_MM','EM_PAD_LENGTH_MM','EM_PAD_GAP_MM',
        'EM_MAX_DELTA_S','EM_MAX_PASSES','EM_HB_ORDER','EM_ADAPTIVE_FREQUENCY_GHZ','EM_MIN_CONVERGED_PASSES',
        'EM_INTERPOLATION_TOLERANCE_PERCENT','F_STEP','EM_VERSION','EM_EXE_PATH','CGH40_LIB_PATH',
        'JUNCTION_MODEL','JUNCTION_CLEARANCE_MM','JUNCTION_VALIDATE_TO_GHZ','COPPER_MIN_CLEARANCE_MM')
    fingerprint=dict(geometry_scope='separate_input_output_3port',freqs_ghz=list(config.target_freqs()),
        input_sha256=hashlib.sha256(Path(input_path).read_bytes()).hexdigest(),
        output_sha256=hashlib.sha256(Path(output_path).read_bytes()).hexdigest(),
        config={k:getattr(config,k) for k in keys},
        code_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (Path(__file__),ROOT/'core/dual_em.py',ROOT/'core/board_geometry.py',ROOT/'core/network_contract.py',ROOT/'core/ads_hb_simulator.py',ROOT/'core/version_manager.py')})
    return json.loads(json.dumps(fingerprint))


def check_hfss_messages(folder):
    for path in folder.glob('*.log'):
        text=path.read_text(encoding='utf8',errors='replace')
        bad=[m[0] for m in re.findall(r"['\"]?(\d+)['\"]?\s+conductors?\s+touch\s+lumped\s+port\s+['\"]([^'\"]+)",text,re.I) if int(m[0])!=2]
        if bad or re.search(r'\[error\]',text,re.I):
            raise RuntimeError(f'HFSS原生端口/求解错误，停止本轮并保留现场：{path}')


def validate_convergence(folder):
    convergence=folder/'convergence.csv'
    if not convergence.is_file(): raise RuntimeError('缺少HFSS网格收敛记录，不认定全波有效')
    # 保留官方收敛表，逐行按列名定位 Delta S，禁止把端口编号或通带S值当成收敛量。
    text=convergence.read_text(errors='replace');lines=text.splitlines();delta_values=[];column=None
    import csv
    delimiter='|' if any('|' in line and re.search(r'delta\s*s',line,re.I) for line in lines) else ','
    for row in csv.reader(lines,delimiter=delimiter):
        for index,value in enumerate(row):
            if re.search(r'delta\s*s',value,re.I): column=index
        if column is not None and len(row)>column:
            try: delta_values.append(float(row[column]))
            except ValueError: pass
    if not delta_values or not math.isfinite(delta_values[-1]) or delta_values[-1]>config.EM_MAX_DELTA_S:
        raise RuntimeError('HFSS网格未确认收敛；检查convergence.csv，禁止将未收敛数据标记DONE')
    target=re.search(r'Target Consecutive Passes\s*:\s*(\d+)',text,re.I)
    current=re.search(r'Current Consecutive Passes\s*:\s*(\d+)',text,re.I)
    if not re.search(r'^\s*Converged\s*:\s*Yes\s*$',text,re.M|re.I) or not target or not current or int(target[1])!=config.EM_MIN_CONVERGED_PASSES or int(current[1])<config.EM_MIN_CONVERGED_PASSES:
        raise RuntimeError('HFSS收敛状态或连续轮数未确认，禁止将未收敛数据标记DONE')
    return delta_values[-1]


def read_hfss_timings(folder):
    """读取本次HFSS原生profile，不把总时间猜分成网格和扫频时间。"""
    result=dict(hfss_modeling_sec=None,hfss_analyze_sec=None,initial_meshing_sec=None,
                adaptive_meshing_sec=None,frequency_sweep_sec=None,hfss_solution_sec=None)
    script_times=folder/'hfss_timings.json'
    if script_times.is_file():
        try:
            data=json.loads(script_times.read_text(encoding='utf8'))
            for key in ('hfss_modeling_sec','hfss_analyze_sec'):
                value=data.get(key)
                if isinstance(value,(int,float)) and math.isfinite(value) and value>=0: result[key]=value
        except (OSError,ValueError):
            result['timing_note']='HFSS脚本计时文件不完整'
    profiles=list(folder.glob('*.aedtresults/**/*.profile'))
    if len(profiles)!=1:
        result['profile_note']='未取得唯一HFSS profile；缺失项为null，不补估算'
        return result
    result['profile_file']=str(profiles[0])
    try:
        text=profiles[0].read_text(encoding='utf8',errors='replace')
    except OSError as exc:
        result['profile_note']='HFSS profile暂不可读: '+str(exc)
        return result
    names={'Initial Meshing':'initial_meshing_sec','Adaptive Meshing':'adaptive_meshing_sec',
           'Frequency Sweep':'frequency_sweep_sec','Solution Process':'hfss_solution_sec'}
    for block in re.split(r"\$begin 'ProfileGroup'",text):
        name=re.search(r"Name='([^']+)'",block)
        elapsed=re.search(r"I\(1, 'Elapsed Time', '(\d+):(\d{2}):(\d{2})'\)",block)
        if name and name[1] in names and elapsed:
            hours,minutes,seconds=map(int,elapsed.groups())
            if minutes<60 and seconds<60: result[names[name[1]]]=hours*3600+minutes*60+seconds
    return result


def run_em_cstl_pipeline(version=config.ALGORITHM_VERSION,reuse_hfss=None,reuse_input_hfss=None):
    stage3=ROOT/'results/03_joint_evaluation';base=ROOT/'results/04_em_filleted_validation'
    folder=Path(reuse_hfss).resolve() if reuse_hfss else base/'output_3port'/time.strftime('%Y%m%d_%H%M%S')
    folder.mkdir(parents=True,exist_ok=bool(reuse_hfss));start=time.time();target_notice=False
    ip=stage3/'best_joint_input_circuit.net';op=stage3/'best_joint_output_circuit.net'
    summary_path=base/'em_filleted_summary.json'
    if summary_path.is_file():
        (folder/f'previous_summary_{time.time_ns()}.json').write_bytes(summary_path.read_bytes())
    timing_start=time.perf_counter();hfss_started=None;hb_started=None
    timings=dict(hfss_reused=bool(reuse_hfss),hfss_process_sec=0.0,ads_hb_sec=0.0,
        hfss_modeling_sec=None,initial_meshing_sec=None,adaptive_meshing_sec=None,frequency_sweep_sec=None)
    summary=dict(state='RUNNING',version=version,geometry_scope='separate_input_output_3port',run_dir=str(folder),
        timings=timings,hb_order=config.EM_HB_ORDER,stage3_hb_order=config.HB_ORDER,
        hfss_max_frequency_ghz=config.EM_HB_ORDER*config.TARGET_BAND[1],
        consecutive_passes=config.EM_MIN_CONVERGED_PASSES,
        interpolation_tolerance_percent=config.EM_INTERPOLATION_TOLERANCE_PERCENT)
    try:
        from version_manager import reusable_result
        if not reusable_result(json.loads((stage3/'joint_eval_summary.json').read_text(encoding='utf8'))):
            raise ValueError('阶段三结果缺少当前源码/配置/网表溯源，必须重新完成前三阶段')
        fingerprint=stage4_fingerprint(ip,op)
        summary.update(fingerprint=fingerprint)
        atomic_write_json(str(folder/'run_manifest.json'),summary)
        output=network_layout(op.read_text(encoding='utf8'),'out',lumped_pads=False)
        name='Filleted_Stepped_3Port' if config.CORNER_STYLE=='filleted' else 'Stepped_Rect_3Port'
        board=apply_board_fillets(dict(networks=[output],polygons=output['polygons'],name=name,
            bounds=output['polygons'][0].bounds))
        script,snp=write_hfss_script(board,folder,reuse=bool(reuse_hfss))
        timings['python_preparation_sec']=time.perf_counter()-timing_start
        if len(output['ports'])!=3: raise ValueError('正式阶段四必须恰好三个输出端口')
        ensure_license()
        log_path=folder/'hfss_solver.log'
        if not reuse_hfss:
            print('[阶段四] 输出网络 HFSS S3P；固定阶段三W/L：'+str(script),flush=True)
            hfss_started=time.perf_counter()
            with log_path.open('w',encoding='utf8') as log:
                proc=subprocess.Popen([config.EM_EXE_PATH,'-ng','-RunScriptAndExit',str(script)],cwd=folder,
                    stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                try:
                    while proc.poll() is None:
                        check_hfss_messages(folder)
                        if time.time()-start>config.EM_TIMEOUT_SECONDS: raise TimeoutError('HFSS求解超时')
                        if time.time()-start>3600 and not target_notice:
                            print('[阶段四] 已超过一小时目标，求解继续；检查实时日志和profile',flush=True)
                            target_notice=True
                        print(f'[阶段四] 输出三端口求解中，已用 {time.time()-start:.0f}s；{folder}',flush=True)
                        time.sleep(15)
                except BaseException:
                    if proc.poll() is None:
                        subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True)
                    raise
            timings['hfss_process_sec']=time.perf_counter()-hfss_started
            timings.update(read_hfss_timings(folder))
            if proc.returncode: raise RuntimeError(f'HFSS退出码{proc.returncode}：{log_path}')
        check_hfss_messages(folder)
        qc=validate_touchstone(snp,3);delta_s=validate_convergence(folder)
        atomic_write_json(str(folder/'hfss_qc.json'),dict(**qc,max_delta_s=delta_s))
        input_geom,src,dst=input_board(ip.read_text(encoding='utf8'))
        input_folder=Path(reuse_input_hfss).resolve() if reuse_input_hfss else folder/'input_3port'
        input_script,input_snp=write_hfss_script(input_geom,input_folder,reuse=bool(reuse_input_hfss))
        if not reuse_input_hfss:
            print('[阶段四] 输入三端口 HFSS 求解：'+str(input_script),flush=True)
            with (input_folder/'hfss_solver.log').open('w',encoding='utf8') as log:
                proc=subprocess.Popen([config.EM_EXE_PATH,'-ng','-RunScriptAndExit',str(input_script)],cwd=input_folder,
                    stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                started=time.monotonic()
                try:
                    while proc.poll() is None:
                        check_hfss_messages(input_folder)
                        if time.monotonic()-started>config.EM_TIMEOUT_SECONDS: raise TimeoutError('输入HFSS求解超时')
                        if time.time()-start>3600 and not target_notice:
                            print('[阶段四] 已超过一小时目标，求解继续；检查实时日志和profile',flush=True)
                            target_notice=True
                        print(f'[阶段四] 输入三端口求解中，已用 {time.monotonic()-started:.0f}s',flush=True)
                        time.sleep(15)
                except BaseException:
                    if proc.poll() is None: subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True)
                    raise
            timings['input_hfss_process_sec']=time.monotonic()-started
            if proc.returncode: raise RuntimeError(f'输入HFSS退出码{proc.returncode}')
        check_hfss_messages(input_folder)
        input_qc=validate_touchstone(input_snp,3);input_delta_s=validate_convergence(input_folder)
        atomic_write_json(str(input_folder/'hfss_qc.json'),dict(**input_qc,max_delta_s=input_delta_s))
        atomic_write_json(str(folder/'stage4_timings.json'),timings)
        points = []
        hb_started = time.perf_counter()
        configs_to_try = [(config.PIN_DBM, config.EM_HB_ORDER, 1.0)]
        for f in config.target_freqs():
            run_id = f'output_em_{f:.6f}'
            result = None
            sim_success = False
            for p_start, order, p_step in configs_to_try:
                print(f'[阶段四] {f:.2f} GHz 开始固定 {config.PIN_DBM:.1f} dBm、{order} 阶 HB',flush=True)
                sim = ADSHBSimulator(
                    ads_root=config.ADS_ROOT,
                    cgh40_lib_path=config.CGH40_LIB_PATH,
                    work_dir=str(folder / 'ads_runs'),
                    pin_start=p_start,
                    pin_stop=config.PIN_DBM,
                    pin_step=p_step,
                    hb_order=order,
                    clean_temp=False,
                    retry_license=False,
                )
                net, contract = dual_hb_netlist(
                    board_hb_netlist, sim, input_geom, board, input_snp, snp, ip, op, f, src, dst, run_id
                )
                net, removed = re.subn(r'OutputPlan:HB1_Output\s*\\\n(?:[^\n]*\\\n)*[^\n]*\n', '', net)
                if removed != 1 or ' OutputPlan="HB1_Output"' not in net:
                    raise ValueError('无法安全移除 HB 批处理旧测量表达式')
                net = net.replace(' OutputPlan="HB1_Output"', '')
                net = re.sub(r'^(?:Pdel_W|Pdel_dBm|Pdc|P_In_Watts|PAE|Gain_Transducer)=.*\n', '', net, flags=re.M)
                if net.count('MaxIters=100') != 1:
                    raise ValueError('无法唯一设置七阶 HB 牛顿阻尼')
                net = net.replace('MaxIters=100', 'MaxIters=100 UseOptDamp=1')
                atomic_write_json(str(folder / 'port_dc_contract.json'), contract)
                res = sim.simulate_netlist(net, run_id=run_id)
                warning_paths = [folder/'ads_runs'/(run_id+'.stdout.txt'),
                                 folder/'ads_runs'/(run_id+'.stderr.txt'),
                                 folder/'ads_runs'/(run_id+'_data')/'logFile.txt']
                truncation_warnings=[]
                for warning_path in warning_paths:
                    if warning_path.is_file():
                        for line in warning_path.read_text(encoding='utf8',errors='replace').splitlines():
                            if 'truncation' in line.lower() and line.strip() not in truncation_warnings:
                                truncation_warnings.append(line.strip())
                atomic_write_json(str(folder/f'{run_id}_warnings.json'),dict(
                    freq_ghz=f,paths=[str(p) for p in warning_paths],truncation_warnings=truncation_warnings))
                if truncation_warnings:
                    print(f'[阶段四] {f:.2f} GHz HB截断警告: '+ ' | '.join(truncation_warnings),flush=True)
                if res.success:
                    values = (res.pae_at_33, res.pout_at_33, res.pdc_at_33)
                    if (abs(res.selected_pin - config.PIN_DBM) <= 1e-8 and
                        all(map(math.isfinite, values)) and values[2] > 0 and 0 <= values[0] <= 100):
                        result = res
                        sim_success = True
                        break
            if not sim_success or result is None:
                raise RuntimeError(f'双网EM+HB {f} GHz 固定 {config.PIN_DBM:g} dBm 失败；检查 {folder / "ads_runs"}：{getattr(res,"error_msg","")}')
            power = 10 ** ((result.pout_at_33 - 30) / 10)
            points.append(dict(
                freq_ghz=f,
                pin_dbm=config.PIN_DBM,
                pae=result.pae_at_33,
                pout=result.pout_at_33,
                gain=result.pout_at_33 - config.PIN_DBM,
                pdc=result.pdc_at_33,
                truncation_warnings=truncation_warnings,
                de_percent=100 * power / result.pdc_at_33,
                pin_accepted_w=result.pin_accepted_w[result.pin_dbm.index(result.selected_pin)],
                pae_available_percent=100 * (power - 10 ** ((config.PIN_DBM - 30) / 10)) / result.pdc_at_33,
            ))
            atomic_write_json(str(folder / 'ads_points.json'), points)
            print(f'[阶段四] {f:.2f} GHz：PAE={points[-1]["pae"]:.2f}%，Pout={points[-1]["pout"]:.3f} dBm', flush=True)
        timings['ads_hb_sec']=time.perf_counter()-hb_started
        hb_started=None
        timings['elapsed_before_reporting_sec']=time.perf_counter()-timing_start
        atomic_write_json(str(folder/'stage4_timings.json'),timings)
        if stage4_fingerprint(ip,op)!=fingerprint: raise RuntimeError('求解期间网表或配置发生变化，拒绝混用结果')
        baseline=json.loads((stage3/'joint_eval_summary.json').read_text(encoding='utf8'))
        same_conditions=(baseline.get('state')=='DONE' and baseline.get('freqs_ghz')==list(config.target_freqs())
            and baseline.get('pin_sweep',[])[:2]==[config.PIN_DBM,config.PIN_DBM])
        summary.update(state='DONE',hfss_version=config.EM_VERSION,freqs_ghz=list(config.target_freqs()),
            results=points,pae_mean=band_average(config.target_freqs(),[p['pae'] for p in points]),
            pae_min=min(p['pae'] for p in points),pout_min=min(p['pout'] for p in points),
            gain_min=min(p['gain'] for p in points),de_mean=band_average(config.target_freqs(),[p['de_percent'] for p in points]),
            de_peak=max(p['de_percent'] for p in points),em_qc=qc,max_delta_s=delta_s,
            sparameter_file=str(snp),sparameter_sha256=hashlib.sha256(snp.read_bytes()).hexdigest(),
            input_sparameter_file=str(input_snp),input_sparameter_sha256=hashlib.sha256(input_snp.read_bytes()).hexdigest(),
            input_em_qc=input_qc,input_max_delta_s=input_delta_s,
            elapsed_sec=time.time()-start,corner_style=config.CORNER_STYLE,solver_log=str(log_path),
            input_sha256=fingerprint['input_sha256'],output_sha256=fingerprint['output_sha256'],
            capacitor_model='unchanged_stage3_ADS_lumped_model; PartNumber_comment_is_not_manufacturer_model',
            comparison_note='输入输出分别EM提取；未包含输入输出间板级电磁耦合；阶段四HB阶数单列',
            hb_power_sweep=[sim.pin_start,sim.pin_stop,sim.pin_step])
        from version_manager import finish_result
        finish_result(summary,[('in',ip),('out',op)],[
            ('整机平均PAE',summary['pae_mean'],'>=',config.CO_TUNE_TARGET_PAE,'performance'),
            ('最低PAE',summary['pae_min'],'>=',config.HB_PAE_MIN_PERCENT,'performance'),
            ('Pout最低',summary['pout_min'],'>=',config.POUT_MIN_FLOOR,'required'),
            ('Gain最低',summary['gain_min'],'>=',config.MIN_GAIN_REQUIRED_DB,'required')])
        if same_conditions:
            summary['stage3_reference']={k:baseline.get(k) for k in ('timestamp','pae_mean','pae_min','pout_min')}
            summary['pae_delta_pp']=summary['pae_mean']-baseline['pae_mean']
            summary['hb_order_matches_stage3']=config.EM_HB_ORDER==config.HB_ORDER
        atomic_write_json(str(folder/'em_filleted_summary.json'),summary)
        atomic_write_json(str(summary_path),summary)

        # 自动提升最新成果文件至根目录，并自动生成出版级图件
        import shutil
        for fname in ['convergence.csv', 'board_geometry.json', 'stage4_timings.json']:
            if (folder / fname).is_file():
                shutil.copy2(folder / fname, base / fname)
        shutil.copy2(snp, base / snp.name)

        try:
            from stage4_plotter import generate_stage4_plots
            generate_stage4_plots(str(base),collect_sweep=True)
        except Exception as e:
            print(f"[阶段四出图提示] 自动生成图件略过: {e}", flush=True)

        from pipeline_launch import _write_status
        _write_status('DONE',4,'输入输出S3P与ADS/HB有效；性能达标='+str(summary['performance_pass']))
        return summary
    except BaseException as exc:
        if hfss_started is not None and not timings['hfss_process_sec']:
            timings['hfss_process_sec']=time.perf_counter()-hfss_started
            timings.update(read_hfss_timings(folder))
        if hb_started is not None: timings['ads_hb_sec']=time.perf_counter()-hb_started
        timings['elapsed_before_failure_sec']=time.perf_counter()-timing_start
        atomic_write_json(str(folder/'stage4_timings.json'),timings)
        summary.update(state='PAUSED',error_type=type(exc).__name__,error=str(exc),elapsed_sec=time.time()-start)
        atomic_write_json(str(folder/'status.json'),summary)
        from pipeline_launch import _write_status
        _write_status('PAUSED',4,str(exc))
        print(f'[阶段四][PAUSED] {type(exc).__name__}: {exc}；现场 {folder}',flush=True)
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--version',default=config.ALGORITHM_VERSION)
    parser.add_argument('--reuse-hfss',type=Path,help='复用同一几何/设置已完成的输出EM，仅执行验收与HB')
    parser.add_argument('--reuse-input-hfss',type=Path,help='复用同一几何/设置已完成的输入EM')
    args=parser.parse_args();run_em_cstl_pipeline(args.version,args.reuse_hfss,args.reuse_input_hfss)
