import sys,re,json,subprocess
from pathlib import Path
root=Path.cwd();sys.path[:0]=[str(root/'My_Optimizer'),str(root/'My_Optimizer/core')]
import config
from ads_hb_simulator import ADSHBSimulator
from ads_translator import ADSNetlistTranslator
from circuit_graph import create_3port_input_skeleton
from srft_synthesizer import compute_input_source_impedance
work=root/'work/ads_project_probe/v27_source_reference_sp'
sim=ADSHBSimulator(work_dir=str(work),clean_temp=False)
def extract(name):
 ds=work/(name+'.net.ds')
 d=subprocess.run([sim.dsdump_exe,str(ds)],cwd=work,env=sim.env,capture_output=True,text=True);assert d.returncode==0,d.stderr
 (work/(name+'.dsdump.txt')).write_text(d.stdout,encoding='utf-8')
 ls=d.stdout.splitlines();out=[]
 for i,line in enumerate(ls):
  m=re.match(r'^\s*\d+:\s+([0-9.eE+-]+)\s*$',line)
  if m and i+1<len(ls):
   c=re.match(r'\s*\(([^,]+),\s*([^)]+)\)',ls[i+1])
   if c:
    gamma=complex(float(c[1]),float(c[2]));out.append((float(m[1])/1e9,50*(1+gamma)/(1-gamma)))
 return out
z=extract('tuner_reference')[0][1];assert abs(z-complex(5,-20))<1e-4,z
model=f'model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0 mm'
g=create_3port_input_skeleton();elements=ADSNetlistTranslator().generate_elements(g)
elements=[line for line in elements.splitlines() if not line.startswith(('R:R_Stab ','C:C_Stab '))]
lines=[model,*elements,'Short:I_bias_ground N_P3 0 Mode=0','Port:P1 net_net_tee11 0 Num=1 Z=50','Port:P2 N_P1 0 Num=2 Z=50','SweepPlan:Plan1 Start=2.6 GHz Stop=4 GHz Step=0.7 GHz','S_Param:SP1 SweepPlan="Plan1"']
(work/'input_source_model.net').write_text('\n'.join(lines),encoding='utf-8')
p=subprocess.run([sim.sim_exe,'input_source_model.net'],cwd=work,env=sim.env,capture_output=True,text=True)
(work/'input_source_model.log').write_text(p.stdout+p.stderr,encoding='utf-8');assert p.returncode==0,p.stdout+p.stderr
results=[]
for f,zads in extract('input_source_model'):
 zmodel=compute_input_source_impedance(g,f);results.append({'freq_ghz':f,'ads_z':[zads.real,zads.imag],'model_z':[zmodel.real,zmodel.imag],'gamma_distance':abs((zads-50)/(zads+50)-(zmodel-50)/(zmodel+50))})
report={'tuner_target':[5,-20],'tuner_ads':[z.real,z.imag],'input_model_comparison':results}
(work/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))
