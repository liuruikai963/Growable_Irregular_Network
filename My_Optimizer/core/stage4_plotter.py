"""Plot verified power sweeps and HFSS geometry; collect HB only when requested."""
import hashlib
import json
import math
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from shapely.geometry import Polygon,box
from board_geometry import draw_copper_polygons

STYLE={'font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False}


def generate_stage4_plots(results_dir,source_summary=None,collect_sweep=False,frequency_count=None,result_band=None):
    """Use a completed attempt; a paused later attempt cannot supply missing curves."""
    folder=Path(results_dir).resolve()
    summary_path=Path(source_summary).resolve() if source_summary else folder/'em_filleted_summary.json'
    summary=json.loads(summary_path.read_text(encoding='utf8'))
    if summary.get('state')!='DONE' or not summary.get('solver_valid'):
        raise ValueError('阶段四没有有效完成的求解结果，禁止生成性能图')
    if summary.get('geometry_scope') not in ('output_only_3port','separate_input_output_3port'):
        raise ValueError('未知阶段四模型范围')
    attempt=Path(summary['run_dir'])
    if json.loads((attempt/'ads_points.json').read_text(encoding='utf8'))!=summary['results']:
        raise ValueError('阶段四摘要与本次 ADS 原始结果点不一致')
    for role in ('input','output'):
        net=folder.parent/'03_joint_evaluation'/f'best_joint_{role}_circuit.net'
        if hashlib.sha256(net.read_bytes()).hexdigest()!=summary['fingerprint'][role+'_sha256']:
            raise ValueError(f'{role}网表已变化，不能将旧阶段四结果画作当前结果')
    snp=Path(summary['sparameter_file'])
    if hashlib.sha256(snp.read_bytes()).hexdigest()!=summary['sparameter_sha256']:
        raise ValueError('S3P与本次阶段四摘要指纹不一致')
    if summary['geometry_scope']=='separate_input_output_3port':
        input_snp=Path(summary['input_sparameter_file'])
        if hashlib.sha256(input_snp.read_bytes()).hexdigest()!=summary['input_sparameter_sha256']:
            raise ValueError('输入S3P与本次阶段四摘要指纹不一致')
    geometry_path=attempt/'board_geometry.json'
    geometry=json.loads(geometry_path.read_text(encoding='utf8'))
    source_hash=hashlib.sha256(summary_path.read_bytes()).hexdigest()
    sweep_path=folder/'em_power_sweep.json'
    if collect_sweep:
        collect_stage4_power_sweep(folder,summary,source_hash,snp,frequency_count,result_band)
    sweep=json.loads(sweep_path.read_text(encoding='utf8'))
    if sweep['source_summary_sha256']!=source_hash:
        raise ValueError('功率扫描不属于本次完整阶段四结果')
    for run in sweep['runs']:
        for key in ('netlist','dataset'):
            if hashlib.sha256(Path(run[key]).read_bytes()).hexdigest()!=run[key+'_sha256']:
                raise ValueError('功率扫描原件指纹不匹配')
    outputs=[folder/'stage4_power_sweep_response_4quad.png',folder/'stage4_power_sweep_response_4quad.pdf',folder/'filleted_em_layout.png']
    plot_stage4_power_sweep(sweep,outputs[0],outputs[1],source=sweep_path)
    plot_filleted_em_layout(geometry,outputs[2],source=geometry_path)
    for suffix in ('png','pdf'):
        (folder/f'stage4_fixed_drive_response_4quad.{suffix}').unlink(missing_ok=True)
    return outputs


def collect_stage4_power_sweep(folder,summary,source_hash,snp,frequency_count=None,result_band=None,frequency_list=None):
    """Supplementary 0..nominal Pin sweep; never replace fixed-drive acceptance."""
    import time
    import config
    from ads_hb_simulator import ADSHBSimulator
    from pipeline_stage4_em_filleted import board_hb_netlist, validate_touchstone
    from board_geometry import network_layout
    from dual_em import input_board, dual_hb_netlist
    from version_manager import atomic_write_json
    if summary['hb_order']!=config.EM_HB_ORDER:
        raise ValueError('所选结果的HB阶数与当前阶段四配置不同')
    # Explicitly bind operating conditions; a saved EM result is not a new optimization.
    for key in ('PIN_DBM','VDS_VOLTAGE','VGS_VOLTAGE','HB_FUND_OVERSAMPLE','SUB_ER','SUB_H_MM','SUB_TAND','COPPER_T_MM','COPPER_COND'):
        if summary['fingerprint']['config'][key]!=getattr(config,key):
            raise ValueError('扫描工况已变化: '+key)
    ip=folder.parent/'03_joint_evaluation/best_joint_input_circuit.net'
    op=folder.parent/'03_joint_evaluation/best_joint_output_circuit.net'
    board=dict(networks=[network_layout(op.read_text(encoding='utf8'),'out',lumped_pads=False)])
    is_dual=summary.get('geometry_scope')=='separate_input_output_3port'
    if is_dual:
        input_geom,src,dst=input_board(ip.read_text(encoding='utf8'))
        input_snp=Path(summary['input_sparameter_file'])
        if hashlib.sha256(input_snp.read_bytes()).hexdigest()!=summary['input_sparameter_sha256']:
            raise ValueError('输入S3P指纹不一致')
        validate_touchstone(input_snp,3);validate_touchstone(snp,3)
    pin_start=min(0,config.PIN_DBM-1)
    count=math.ceil(config.PIN_DBM-pin_start);step=(config.PIN_DBM-pin_start)/count
    sim=ADSHBSimulator(ads_root=config.ADS_ROOT,cgh40_lib_path=config.CGH40_LIB_PATH,
        vds=config.VDS_VOLTAGE,vgs=config.VGS_VOLTAGE,
        work_dir=str(folder/'power_sweep_runs'),pin_start=pin_start,pin_stop=config.PIN_DBM,
        pin_step=step,hb_order=summary['hb_order'],clean_temp=False,retry_license=False)
    started=time.perf_counter();runs=[]
    frequencies=summary['freqs_ghz']
    if frequency_list is not None:
        frequencies=list(map(float,frequency_list))
        if (len(frequencies)<2 or any(not math.isfinite(f) for f in frequencies)
                or any(b<=a for a,b in zip(frequencies,frequencies[1:]))
                or min(frequencies)<min(summary['freqs_ghz']) or max(frequencies)>max(summary['freqs_ghz'])):
            raise ValueError('补扫频点必须递增且位于已验证阶段四频段内')
        if frequency_count is not None or result_band is not None:
            raise ValueError('显式频点与等距扫描选项不能同时指定')
    if frequency_count is not None:
        if frequency_count<2: raise ValueError('结果评价至少需要两个频点')
        lo,hi=result_band if result_band else (min(frequencies),max(frequencies))
        if not min(frequencies)<=lo<hi<=max(frequencies):
            raise ValueError('结果扫描频段必须位于已验证阶段四频段内')
        frequencies=[round(lo+i*(hi-lo)/(frequency_count-1),9) for i in range(frequency_count)]
    sweep=dict(source_summary_sha256=source_hash,hb_order=summary['hb_order'],freqs_ghz=frequencies,
        geometry_scope=summary.get('geometry_scope'),
        pin_dbm=[pin_start+i*step for i in range(count+1)],sparameter_sha256=summary['sparameter_sha256'],runs=runs,
        power_reference=summary.get('power_reference'),purpose='supplementary_power_sweep; fixed_drive_acceptance_unchanged')
    for f in sweep['freqs_ghz']:
        run_id=f'power_sweep_{f:.6f}'
        if is_dual:
            net,_=dual_hb_netlist(board_hb_netlist,sim,input_geom,board,input_snp,snp,ip,op,f,src,dst,run_id)
        else:
            net,_=board_hb_netlist(sim,board,snp,ip,op,f,run_id=run_id)
        result=sim.simulate_netlist(net,run_id=run_id)
        if not result.success: raise RuntimeError(f'{f} GHz功率扫描失败: {result.error_msg}')
        if len(result.pin_dbm)!=len(sweep['pin_dbm']) or any(abs(a-b)>1e-6 for a,b in zip(result.pin_dbm,sweep['pin_dbm'])):
            raise ValueError('功率扫描点不完整')
        sweep['pin_dbm']=result.pin_dbm
        curves=dict(freq_ghz=f,pin=result.pin_dbm,pout=result.pout_dbm,pae=result.pae_percent,
            gain=result.gain_db,pdc=result.pdc_w,pin_accepted_w=result.pin_accepted_w)
        for key,suffix in (('netlist','net'),('dataset','ds')):
            p=Path(sim.work_dir)/f'{run_id}.{suffix}'
            curves[key]=str(p);curves[key+'_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
        anchor=next((p for p in summary['results'] if abs(p['freq_ghz']-f)<1e-8),None)
        curves['nominal_delta']=dict(pae_pp=result.pae_percent[-1]-anchor['pae'],pout_db=result.pout_dbm[-1]-anchor['pout']) if anchor else None
        runs.append(curves)
        print(f'[功率扫描] {f:.2f} GHz：{len(result.pin_dbm)}个真实HB点；标称驱动点差异 {curves["nominal_delta"]}',flush=True)
    sweep['elapsed_sec']=time.perf_counter()-started
    plot_stage4_power_sweep(sweep,None)  # Validate all curves before publishing the dataset.
    atomic_write_json(str(folder/'em_power_sweep.json'),sweep)


def plot_stage4_power_sweep(sweep,out_png,out_pdf=None,source=None):
    runs=sweep['runs'];pins=sweep['pin_dbm']
    if [p['freq_ghz'] for p in runs]!=sweep['freqs_ghz'] or len(pins)<2 or any(b<=a for a,b in zip(pins,pins[1:])):
        raise ValueError('扫描频点或功率坐标不完整')
    for run in runs:
        if run['pin']!=pins or any(len(run[k])!=len(pins) for k in ('pae','pout','gain','pdc','pin_accepted_w')):
            raise ValueError('扫描数据长度或Pin不一致')
        for i,pin in enumerate(pins):
            if not all(math.isfinite(run[k][i]) for k in ('pae','pout','gain','pdc','pin_accepted_w')) or run['pdc'][i]<=0:
                raise ValueError('扫描包含非有限值或非正直流功耗')
            expected=100*(10**((run['pout'][i]-30)/10)-run['pin_accepted_w'][i])/run['pdc'][i]
            if abs(run['gain'][i]-(run['pout'][i]-pin))>1e-6 or abs(run['pae'][i]-expected)>1e-6:
                raise ValueError('扫描PAE或增益与原始功率参考不一致')
    if out_png is None: return
    panels=[('pout','gain',r'$P_{\mathrm{out}}$ (dBm)','Gain (dB)',r'(a) Gain vs. $P_{\mathrm{out}}$'),
        ('pout','pae',r'$P_{\mathrm{out}}$ (dBm)','PAE (%)',r'(b) PAE vs. $P_{\mathrm{out}}$'),
        ('pin','pout',r'$P_{\mathrm{in}}$ (dBm)',r'$P_{\mathrm{out}}$ (dBm)',r'(c) $P_{\mathrm{out}}$ vs. $P_{\mathrm{in}}$'),
        ('pout','pdc',r'$P_{\mathrm{out}}$ (dBm)',r'$P_{\mathrm{dc}}$ (W)',r'(d) $P_{\mathrm{dc}}$ vs. $P_{\mathrm{out}}$')]
    with plt.rc_context({'font.family':'DejaVu Sans','font.size':12,'axes.titlesize':14,'axes.labelsize':13}):
        fig,axes=plt.subplots(2,2,figsize=(12.8,9.2))
        colors=list(plt.get_cmap('tab20').colors)[::2]+list(plt.get_cmap('tab20').colors)[1::2];markers=['o','s','^','D','v','P','X','<','>','h','*','p']
        for ax,(x,y,xlabel,ylabel,title) in zip(axes.flat,panels):
            for i,run in enumerate(runs):
                ax.plot(run[x],run[y],color=colors[i%len(colors)],marker=markers[i%len(markers)],
                    markevery=max(1,len(pins)//6),ms=5,lw=1.8,label=f'{run["freq_ghz"]:.2f} GHz')
            ax.set(xlabel=xlabel,ylabel=ylabel,title=title);ax.grid(ls=':',alpha=.35);ax.margins(x=.035,y=.09)
            ax.tick_params(direction='in',top=True,right=True)
        handles,labels=axes[0,0].get_legend_handles_labels()
        fig.legend(handles,labels,loc='upper center',bbox_to_anchor=(.5,.995),ncol=min(5,len(runs)),frameon=False,fontsize=11)
        axes[1,0].set_xlim(pins[0],pins[-1])
        fig.subplots_adjust(left=.09,right=.97,bottom=.12,top=.85 if len(runs)>10 else .90,wspace=.30,hspace=.42)
        scope='Input and output EM (separate)' if sweep.get('geometry_scope')=='separate_input_output_3port' else 'Output-network EM + input-network ADS'
        fig.text(.5,.035,f'{scope} / HB order {sweep["hb_order"]}; '
            f'available Pin = {pins[0]:g}–{pins[-1]:g} dBm\nPAE uses net accepted RF input power; lines connect solved HB samples.',ha='center',fontsize=10,color='#56616e')
        meta={'Source':str(source),'SourceSHA256':hashlib.sha256(Path(source).read_bytes()).hexdigest()} if source else {}
        fig.savefig(out_png,dpi=300,metadata=meta,bbox_inches='tight',pad_inches=.02)
        if out_pdf: fig.savefig(out_pdf,metadata={'Title':'Stage 4 power sweep','Subject':json.dumps(meta)},bbox_inches='tight',pad_inches=.02)
        plt.close(fig)


def plot_filleted_em_layout(geo_data,out_png,source=None):
    exteriors=geo_data['polygons'];holes=geo_data.get('holes',[[] for _ in exteriors])
    if len(holes)!=len(exteriors): raise ValueError('铜箔外环与内孔数量不一致')
    polygons=[Polygon(shell,voids) for shell,voids in zip(exteriors,holes)]
    if any(not p.is_valid for p in polygons): raise ValueError('保存的HFSS铜箔无效')
    ports=geo_data['ports']
    if len(ports)!=3: raise ValueError('输出三端口映射无效')
    with plt.rc_context(STYLE):
        fig,ax=plt.subplots(figsize=(11,7))
        draw_copper_polygons(ax,polygons,fc='#d89a47',ec='#765023',lw=1,zorder=2)
        try:
            from board_geometry import network_layout
            cand = Path('My_Optimizer/results/03_joint_evaluation/best_joint_output_circuit.net')
            if not cand.exists():
                cand = Path('My_Optimizer/results/01_output_network/best_3port_circuit.net')
            if cand.exists():
                out_net = network_layout(cand.read_text(encoding='utf-8'), 'out', lumped_pads=False)
                j_cells = list(out_net.get('connections', {}).values())
                if j_cells:
                    flat_cells = []
                    for jc in j_cells:
                        if jc.geom_type == 'MultiPolygon': flat_cells.extend(jc.geoms)
                        else: flat_cells.append(jc)
                    draw_copper_polygons(ax, flat_cells, fc='#FFF59D', ec='#E65100', lw=1.5, linestyle='--', alpha=0.55, zorder=5)
        except Exception:
            pass
        import matplotlib.patches as mpatches
        legend_elements = [
            mpatches.Patch(facecolor='#d89a47', edgecolor='#765023', label='普通微带传输线 (3D FEM 倒圆角铜箔)'),
            mpatches.Patch(facecolor='#FFF59D', edgecolor='#E65100', linestyle='--', label='MTEE 物理三通单元 (MTEE Cell 接口参考面)'),
        ]
        ax.legend(handles=legend_elements, loc='upper left', framealpha=0.9, fontsize=9)
        for p in geo_data.get('ground_pads',[]):
            draw_copper_polygons(ax,[box(p['x']-p['width']/2,p['y']-p['length']/2,p['x']+p['width']/2,p['y']+p['length']/2)],fc='#d89a47',ec='#765023',lw=1,zorder=2)
        for i,(p,name) in enumerate(zip(ports,('Drain','RF · 隔直电容前','VDD'))):
            x,y,w=p['x'],p['y'],p['width']
            if p['axis']=='X': ax.plot([x,x],[y-w/2,y+w/2],color='#286488',lw=2,zorder=4)
            elif p['axis']=='Y': ax.plot([x-w/2,x+w/2],[y,y],color='#286488',lw=2,zorder=4)
            else: raise ValueError('未知端口参考面方向')
            ax.annotate(f'P{i+1} · {name}',(x,y),xytext=((-15,-24),(12,18),(0,26))[i],textcoords='offset points',ha='center',fontsize=10,color='#204b70',arrowprops=dict(arrowstyle='-',color='#204b70'))
        x0,y0,x1,y1=geo_data['bounds'];margin=.2*max(x1-x0,y1-y0,5)
        ax.set(xlim=(x0-margin,x1+margin),ylim=(y0-margin,y1+margin),xlabel='x / mm',ylabel='y / mm')
        ax.set_aspect('equal');ax.grid(ls=':',alpha=.4)
        ax.set_title('阶段四 HFSS 输出三端口铜箔 · 保存的实际求解几何',fontsize=15,pad=16)
        fig.text(.08,.055,'图示输出微带及接头 EM 几何；输入网络范围见本次求解记录。临时参考面，非加工图。',fontsize=10,color='#526474')
        digest=hashlib.sha256(Path(source).read_bytes()).hexdigest() if source else ''
        fig.text(.08,.025,'来源：board_geometry.json  |  SHA-256: '+digest[:16],fontsize=9,color='#697986')
        fig.subplots_adjust(left=.08,right=.96,top=.88,bottom=.15)
        fig.savefig(out_png,dpi=260,metadata={'Source':str(source),'SourceSHA256':digest})
        plt.close(fig)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--source-summary',type=Path,help='明确选择已完成的历史阶段四摘要')
    parser.add_argument('--collect-sweep',action='store_true',help='仅补跑ADS功率扫描，不调用HFSS')
    parser.add_argument('--frequency-count',type=int,help='独立结果扫描频点数，不改变优化配置')
    parser.add_argument('--result-band',type=float,nargs=2,help='结果补扫频段GHz，不改变优化配置')
    args=parser.parse_args()
    generate_stage4_plots(Path(__file__).resolve().parents[1]/'results/04_em_filleted_validation',args.source_summary,args.collect_sweep,args.frequency_count,args.result_band)
