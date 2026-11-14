"""Plot measured frequency points at fixed drive; never synthesize a power sweep."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
sys.path[:0]=[str(ROOT/'My_Optimizer'),str(ROOT/'My_Optimizer/core')]
from version_manager import reusable_result


def draw(source):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    source=Path(source);data=json.loads(source.read_text(encoding='utf8'))
    if not reusable_result(data): raise ValueError('结果失效或缺少源码/配置/网表溯源，禁止绘图')
    em=data.get('geometry_scope')=='output_only_3port'
    points=data['results'];freqs=data['provenance']['freqs_ghz']
    if [p['freq_ghz'] for p in points]!=freqs: raise ValueError('实测频点不完整')
    keys=('pae','pout','gain','pdc') if em else ('pae_percent','pout_dbm','gain_db','pdc_w')
    labels=('PAE (%)','Pout (dBm)','Transducer gain (dB)','DC power (W)')
    with plt.rc_context({'font.family':'DejaVu Sans','font.size':9}):
        fig,axes=plt.subplots(2,2,figsize=(7,4.6),layout='constrained')
        for ax,key,label in zip(axes.flat,keys,labels):
            ax.plot(freqs,[p[key] for p in points],'o-',lw=1.2,ms=4)
            ax.set(xlabel='Frequency (GHz)',ylabel=label);ax.grid(alpha=.2)
        status='requirements met' if data['performance_pass'] else 'requirements unmet'
        fig.suptitle(f"{'Output EM + ADS' if em else 'ADS joint PA'}; Pin={data['provenance']['pin_dbm']:g} dBm; {status}")
        target=Path(__file__).parent/'fixed_drive_frequency_response'
        for suffix in ('.png','.pdf'): fig.savefig(target.with_suffix(suffix),dpi=300)
        plt.close(fig)
    target.with_suffix('.json').write_text(json.dumps(dict(source=str(source.resolve()),
        sha256=hashlib.sha256(source.read_bytes()).hexdigest(),provenance=data['provenance'],
        note='measured frequency samples only; no power sweep or saturation claim'),indent=2),encoding='utf8')
    return target.with_suffix('.png')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('summary',type=Path)
    print(draw(parser.parse_args().summary))
