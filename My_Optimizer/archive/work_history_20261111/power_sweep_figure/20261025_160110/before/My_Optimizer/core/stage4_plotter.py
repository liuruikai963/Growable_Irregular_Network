"""Plot saved stage-four results and the exact HFSS geometry; never launch solvers."""
import hashlib
import json
import math
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from shapely.geometry import Polygon,box
from board_geometry import draw_copper_polygons

STYLE={'font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False}


def generate_stage4_plots(results_dir):
    """Regenerate figures only from the completed attempt and its recorded sources."""
    folder=Path(results_dir).resolve()
    summary_path=folder/'em_filleted_summary.json'
    summary=json.loads(summary_path.read_text(encoding='utf8'))
    if summary.get('state')!='DONE' or not summary.get('solver_valid'):
        raise ValueError('阶段四没有有效完成的求解结果，禁止生成性能图')
    if summary.get('geometry_scope')!='output_only_3port':
        raise ValueError('当前出图接口仅支持输出三端口，不能猜测其他端口映射')
    attempt=Path(summary['run_dir'])
    if json.loads((attempt/'ads_points.json').read_text(encoding='utf8'))!=summary['results']:
        raise ValueError('阶段四摘要与本次 ADS 原始结果点不一致')
    for role in ('input','output'):
        net=folder.parent/'03_joint_evaluation'/f'best_joint_{role}_circuit.net'
        if hashlib.sha256(net.read_bytes()).hexdigest()!=summary['fingerprint'][role+'_sha256']:
            raise ValueError(f'{role}网表已变化，不能将旧阶段四结果画作当前结果')
    snp=folder/'Filleted_Stepped_3Port.s3p'
    if hashlib.sha256(snp.read_bytes()).hexdigest()!=summary['sparameter_sha256']:
        raise ValueError('S3P与本次阶段四摘要指纹不一致')
    geometry_path=folder/'board_geometry.json'
    if geometry_path.read_bytes()!=(attempt/'board_geometry.json').read_bytes():
        raise ValueError('展示几何与实际HFSS求解几何不一致')
    geometry=json.loads(geometry_path.read_text(encoding='utf8'))
    outputs=[folder/'stage4_fixed_drive_response_4quad.png',folder/'stage4_fixed_drive_response_4quad.pdf',folder/'filleted_em_layout.png']
    plot_stage4_fixed_drive_response(summary,outputs[0],outputs[1],source=summary_path)
    plot_filleted_em_layout(geometry,outputs[2],source=geometry_path)
    return outputs


def plot_stage4_fixed_drive_response(summary,out_png,out_pdf=None,source=None):
    points=summary['results']
    if [p['freq_ghz'] for p in points]!=summary['freqs_ghz'] or len(points)<2:
        raise ValueError('频点与阶段四摘要不一致')
    pin=points[0]['pin_dbm']
    for p in points:
        if not all(math.isfinite(p[k]) for k in ('freq_ghz','pin_dbm','pae','pout','gain','pdc')) or p['pdc']<=0 or not 0<=p['pae']<=100:
            raise ValueError('性能图包含无效结果点')
        if p['pin_dbm']!=pin or abs(p['gain']-(p['pout']-pin))>1e-6:
            raise ValueError('固定驱动或转换增益参考不一致')
    freqs=[p['freq_ghz'] for p in points]
    panels=[('gain','转换增益 / dB','(a) 固定驱动转换增益','Gain最低'),('pae','PAE / %','(b) 功率附加效率','整机平均PAE'),('pout','输出功率 / dBm','(c) 固定驱动输出功率','Pout最低'),('pdc','直流功耗 / W','(d) 直流功耗',None)]
    with plt.rc_context(STYLE):
        fig,axes=plt.subplots(2,2,figsize=(11,8),layout='constrained')
        fig.suptitle(f'阶段四 · 输出 HFSS S3P + 原输入 ADS/HB · 固定可用 Pin = {pin:g} dBm',fontsize=15)
        for ax,(key,ylabel,title,metric) in zip(axes.flat,panels):
            ax.plot(freqs,[p[key] for p in points],'-o',color='#236283',lw=1.6,ms=5,label='本次保存的 HB 结果点')
            requirement=next((a for a in summary.get('acceptance',[]) if a['metric']==metric),None)
            if requirement:
                prefix='带内平均值目标' if key=='pae' else '设计下限'
                ax.axhline(requirement['threshold'],ls='--',lw=1,color='#ad3a3a',label=f"{prefix} {requirement['threshold']:g}")
            ax.set(title=title,xlabel='频率 / GHz',ylabel=ylabel,xticks=freqs)
            ax.grid(ls=':',alpha=.45);ax.legend(fontsize=8,loc='best')
        fig.supxlabel('PAE 扣除 PA 输入端净接受 RF 功率；增益 = Pout − 外部可用 Pin。连线仅连接已求解频点。',fontsize=10)
        meta={'Source':str(source),'SourceSHA256':hashlib.sha256(Path(source).read_bytes()).hexdigest()} if source else {}
        fig.savefig(out_png,dpi=260,metadata=meta)
        if out_pdf: fig.savefig(out_pdf,metadata={'Title':'Stage 4 fixed-drive HB results','Subject':json.dumps(meta)})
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
        fig.text(.08,.055,'仅输出微带与接头进入 EM；输入网络、晶体管及外置电容仍在 ADS。临时参考面，非加工图。',fontsize=10,color='#526474')
        digest=hashlib.sha256(Path(source).read_bytes()).hexdigest() if source else ''
        fig.text(.08,.025,'来源：board_geometry.json  |  SHA-256: '+digest[:16],fontsize=9,color='#697986')
        fig.subplots_adjust(left=.08,right=.96,top=.88,bottom=.15)
        fig.savefig(out_png,dpi=260,metadata={'Source':str(source),'SourceSHA256':digest})
        plt.close(fig)


if __name__=='__main__':
    generate_stage4_plots(Path(__file__).resolve().parents[1]/'results/04_em_filleted_validation')
