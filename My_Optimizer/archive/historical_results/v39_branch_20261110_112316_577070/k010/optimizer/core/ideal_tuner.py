"""Lossless pull tuners using ADS's equation based S_Port primitive.

ADS 2020 Loadpull/Source_Tuner_Zsweep_wHarm_Zs_1 uses
int(min(abs(freq)/Fund_Freq+1.5,...)) to select harmonic terminations.
The reciprocal two-port below presents Gamma at port 2 when port 1 is
terminated in external 50 ohms; S is unitary, preserving available power.
These HB frequency bins describe an ideal test instrument, not hardware.
"""
import hashlib
import json
import math
import re
import subprocess
import threading
from datetime import datetime
from pathlib import Path
import config
from license_manager import ensure_license, ads_environment, check_solver_license


REFERENCE_PLANE = 'Tee11_before_stabilizer'
MODEL = 'ADS_S_Port_lossless_reciprocal_harmonic_bins_v1'
_SOURCE_LOCK = threading.Lock()
_SOURCE_CACHE = None


def _impedance(value, allow_zero=False):
    z = complex(*value) if isinstance(value, (list, tuple)) else complex(value)
    if not math.isfinite(abs(z)) or z.real < 0 or (z.real == 0 and not allow_zero):
        raise ValueError(f'Ideal tuner requires finite passive impedance, positive-real at fundamental: {z}')
    return z


def source_seed_metadata():
    return {'reference': config.IDEAL_SOURCE_REFERENCE, 'reference_plane': REFERENCE_PLANE,
            'model_sha256': hashlib.sha256(Path(config.CGH40_LIB_PATH).read_bytes()).hexdigest(),
            'device_model': config.DEVICE_MODEL, 'vds': config.VDS_VOLTAGE,
            'vgs': config.VGS_VOLTAGE, 'r_stab': config.IN_R_STAB_OHM,
            'c_stab_pf': config.IN_C_STAB_PF, 'drain_termination_ohm': 50.0,
            'freq_list': list(config.target_freqs()), 'tcase': 25.0, 'crth': 5.0,
            'dc_block': 'Short_Mode_1', 'bias_feed': 'Short_Mode_minus1',
            'purpose': 'small_signal_conjugate_seed_not_nonlinear_optimum'}


def source_seed_netlist(freq, run):
    return f'''Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run}"
#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0
Port:P1 N_port1 0 Num=1 Z=50
Port:P2 N_port2 0 Num=2 Z=50
Short:Input_Block N_port1 N_tee11 Mode=1
R:R_stab N_tee11 N_gate R={config.IN_R_STAB_OHM}
C:C_stab N_tee11 N_gate C={config.IN_C_STAB_PF} pF
V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc={config.VGS_VOLTAGE}
Short:Gate_Feed Vs_low N_tee11 Mode=-1
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc={config.VDS_VOLTAGE}
Short:Drain_Feed Vs_high N_drain Mode=-1
Short:Output_Block N_drain N_port2 Mode=1
SweepPlan:Plan1 Start={freq:.15g} GHz Stop={freq:.15g} GHz Step=0.1 GHz
S_Param:SP1 SweepPlan="Plan1" CalcNoise=no
'''


def _seed_from_dump(dump, freq):
    for block in dump.split('* Vectorset name:')[1:]:
        if '"SP1.SP"' not in block.splitlines()[0]:
            continue
        header, body = block.split('----------', 1)
        indices = {m[2]: int(m[1]) for m in re.finditer(r'^\s*(\d+):\s+"([^"\n]+)"', header, re.M)}
        index = indices.get('S[1,1]')
        if index is None:
            raise RuntimeError('Source seed SP dataset missing named S[1,1]')
        lines = body.splitlines()
        for i, line in enumerate(lines):
            match = re.match(r'^\s*\d+:\s+([\d.eE+-]+)\s*$', line)
            if match and abs(float(match[1])/1e9-freq) < 1e-7:
                s11 = complex(*map(float, lines[i+1+index].strip('() \t').split(',')))
                return _impedance((50*(1+s11)/(1-s11)).conjugate())
    raise RuntimeError(f'Source seed missing SP S11 data at {freq} GHz')


def source_points():
    """Run one biased-device characterization per condition; never extrapolate old targets."""
    global _SOURCE_CACHE
    expected = source_seed_metadata()
    with _SOURCE_LOCK:
        if _SOURCE_CACHE is not None and _SOURCE_CACHE['metadata'] == expected:
            return [(p['freq_ghz'], _impedance(p['z_source'])) for p in _SOURCE_CACHE['trajectory']]
        work = Path(__file__).resolve().parents[1]/'work/ideal_source_seed'
        path = work/'trajectory.json'
        try:
            cached = json.loads(path.read_text(encoding='utf8'))
        except (FileNotFoundError, ValueError):
            cached = None
        if not cached or cached.get('metadata') != expected:
            ensure_license()
            work.mkdir(parents=True, exist_ok=True)
            (work/'ADSlibconfig').write_text('CGH40_r6\t'+config.CGH40_LIB_PATH.replace('\\', '/')+'\n', encoding='utf8')
            env = ads_environment()
            trajectory = []
            for freq in config.target_freqs():
                run = f'source_seed_{freq:.6f}'
                (work/(run+'.net')).write_text(source_seed_netlist(freq, run), encoding='utf8')
                dataset = work/(run+'.ds')
                dataset.unlink(missing_ok=True)
                proc = subprocess.run([str(Path(config.ADS_ROOT)/'bin/hpeesofsim.exe'), run+'.net'],
                    cwd=work, env=env, capture_output=True, text=True, errors='replace', timeout=60)
                (work/(run+'.stdout.txt')).write_text(proc.stdout, encoding='utf8')
                (work/(run+'.stderr.txt')).write_text(proc.stderr, encoding='utf8')
                check_solver_license(proc.returncode, proc.stdout, proc.stderr)
                if proc.returncode or not dataset.is_file():
                    raise RuntimeError(f'{freq} GHz biased source seed failed; see {work}: '+proc.stdout+proc.stderr)
                dump = subprocess.run([str(Path(config.ADS_ROOT)/'bin/dsdump.exe'), str(dataset)],
                    cwd=work, env=env, capture_output=True, text=True, errors='replace', timeout=30)
                (work/(run+'.dump.txt')).write_text(dump.stdout, encoding='utf8')
                if dump.returncode:
                    raise RuntimeError('Source seed dsdump failed: '+dump.stderr)
                z = _seed_from_dump(dump.stdout, freq)
                trajectory.append({'freq_ghz': freq, 'z_source': [z.real, z.imag]})
            cached = {'metadata': expected, 'trajectory': trajectory, 'scan_time': datetime.now().isoformat()}
            path.write_text(json.dumps(cached, indent=2, ensure_ascii=False), encoding='utf8')
        points = [(p['freq_ghz'], _impedance(p['z_source'])) for p in cached['trajectory']]
        if [f for f, z in points] != list(config.target_freqs()):
            raise ValueError('Source seed data does not cover configured frequencies exactly')
        _SOURCE_CACHE = cached
        return points


def source_impedance(freq_ghz):
    f = float(freq_ghz)
    points = source_points()
    if not points[0][0] <= f <= points[-1][0]:
        raise ValueError(f'{f} GHz outside configured source boundary; no extrapolation')
    for (f0, z0), (f1, z1) in zip(points, points[1:]):
        if f0 <= f <= f1:
            return z0 + (z1-z0)*(f-f0)/(f1-f0)
    raise ValueError('Invalid source boundary frequency grid')


def _complex_text(z):
    return f'({z.real:.15g}+j*({z.imag:.15g}))'


def source_expression():
    """RFfreq-dependent boundary for an existing multi-frequency HB sweep."""
    points = source_points()
    expr = _complex_text(points[-1][1])
    for (f0, z0), (f1, z1) in reversed(list(zip(points, points[1:]))):
        segment = f'({_complex_text(z0)}+{_complex_text(z1-z0)}*(RFfreq/1e9-{f0:.15g})/{f1-f0:.15g})'
        expr = f'if (RFfreq/1e9<={f1:.15g}) then {segment} else {expr} endif'
    return expr


def harmonics(role):
    configured = getattr(config, f'IDEAL_{role.upper()}_HARMONICS_OHM')
    return {k: _impedance(configured[k], allow_zero=True) for k in range(2, config.HB_ORDER+1)}


def tuner_netlist(name, external_node, device_node, fundamental, role, overrides=None):
    """Port 1 faces external 50 ohms, port 2 faces the specified reference plane."""
    values = harmonics(role)
    values.update(overrides or {})
    z_fund = fundamental if isinstance(fundamental, str) else _complex_text(_impedance(fundamental))
    # DC is isolated explicitly by Short Mode=1; gamma=0 also avoids a singular DC S matrix.
    gamma = ['0', f'(({z_fund})-50)/(({z_fund})+50)']
    gamma += [_complex_text((_impedance(values[k],True)-50)/(_impedance(values[k],True)+50))
              for k in range(2, config.HB_ORDER+1)]
    return f'''{name}_rho=list({','.join(gamma)})
{name}_index=int(min(abs(freq)/RFfreq+1.5,length({name}_rho)))
{name}_g={name}_rho[{name}_index]
{name}_t=sqrt(1-mag({name}_g)^2)
S_Port:{name} {external_node} 0 {device_node} 0 S[1,1]=-conj({name}_g) S[1,2]={name}_t S[2,1]={name}_t S[2,2]={name}_g Z[1]=50 Z[2]=50'''


def source_drive_netlist(freq_ghz=None, z=None):
    fundamental = z if z is not None else (source_expression() if freq_ghz is None else source_impedance(freq_ghz))
    tuner = tuner_netlist('Source_Tuner', 'N_tuner_source', 'N_before_tee', fundamental, 'source')
    return f'''; source reference: {REFERENCE_PLANE}; available RFpower at external 50 ohms
Port:PORT1 N_rf_in 0 Num=1 Z=50 P[1]=dbmtow(RFpower) Freq[1]=RFfreq Noise=no
Short:I_input N_rf_in N_in_probe Mode=0 SaveCurrent=yes
Short:C_in_block N_in_probe N_tuner_source Mode=1
{tuner}
Short:I_tee_probe N_before_tee N_tee11 Mode=0 SaveCurrent=yes
R:R_stab N_tee11 N_gate R={config.IN_R_STAB_OHM}
C:C_stab N_tee11 N_gate C={config.IN_C_STAB_PF} pF
V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc=Vlow SaveCurrent=1
Short:Is_low Vs_low N_gate_choke Mode=0 SaveCurrent=yes
Short:L_gate_choke N_gate_choke N_tee11 Mode=-1'''


def source_boundary():
    return {'reference_plane': REFERENCE_PLANE, 'tuner': MODEL,
            'seed_conditions': source_seed_metadata(),
            'source_fundamental_ohm': [[f, z.real, z.imag] for f, z in source_points()],
            'source_provenance': config.IDEAL_TUNER_SOURCE_PROVENANCE,
            'source_harmonics_ohm': {str(k): [z.real, z.imag] for k, z in harmonics('source').items()},
            'load_harmonics_ohm': {str(k): [z.real, z.imag] for k, z in harmonics('load').items()},
            'power_definition': 'available_at_external_50ohm', 'pin_dbm': config.PIN_DBM,
            'pae_input_definition': 'delivered_power_at_external_50ohm',
            'gain_definition': 'Pout_dBm_minus_available_Pin_dBm',
            'dc_block': 'Short_Mode_1', 'gate_feed': 'Short_Mode_minus1_at_Tee11',
            'r_stab': config.IN_R_STAB_OHM, 'c_stab_pf': config.IN_C_STAB_PF,
            'hb_order': config.HB_ORDER, 'fund_oversample': config.HB_FUND_OVERSAMPLE}
