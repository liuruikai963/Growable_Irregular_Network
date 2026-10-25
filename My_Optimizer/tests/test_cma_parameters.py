"""Independent MLIN parameters must survive injection and junction rebuilding."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'core')]
from pipeline_stage3_joint import _build_tunable_interface,_inject_vector_to_netlists
from network_contract import refresh_netlist_junctions


def dimensions(text):
    return {m[1]:(float(m[2]),float(m[3])) for m in re.finditer(
        r'MLIN:(\w+)[^\n]*?W=([\d.]+) mm L=([\d.]+)',text)}


class IndependentParameters(unittest.TestCase):
    def setUp(self):
        self.ip=ROOT/'results/02_input_network/best_input_circuit.net'
        self.op=ROOT/'results/01_output_network/best_3port_circuit.net'
        self.texts=[p.read_text(encoding='utf8') for p in (self.ip,self.op)]
        self.interface=_build_tunable_interface(str(self.ip),str(self.op))

    def test_complete_dynamic_mapping_and_original_initial_values(self):
        t=self.interface
        expected={(role,name,param) for role,text in zip(('in','out'),self.texts)
                  for name in dimensions(text) for param in ('W','L')}
        self.assertEqual(t['n_vars'],len(expected))
        self.assertEqual({(m['role'],m['name'],m['param']) for m in t['var_meta']},expected)
        self.assertEqual(len(t['var_meta']),len(expected))
        self.assertFalse(any('followers' in m for m in t['var_meta']))
        rebuilt=_inject_vector_to_netlists(t['x0'],t['var_meta'],*self.texts)
        for old,new,role in zip(self.texts,rebuilt,('in','out')):
            self.assertEqual(dimensions(old),dimensions(new))
            self.assertEqual(dimensions(old),dimensions(refresh_netlist_junctions(new,role)))
        # Another line changes N without any hard-coded component count.
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'input.net'
            path.write_text(self.texts[0]+'\nMLIN:Extra a b W=0.7 mm L=2.0 mm\n',encoding='utf8')
            extra=_build_tunable_interface(str(path),str(self.op))
            self.assertEqual(extra['n_vars'],t['n_vars']+2)

    def test_each_coordinate_changes_only_its_own_mlin_parameter(self):
        t=self.interface
        for i,meta in enumerate(t['var_meta']):
            with self.subTest(meta=meta):
                vector=list(t['x0']);vector[i]=round(vector[i]*1.001,6)
                changed=_inject_vector_to_netlists(vector,t['var_meta'],*self.texts)
                for role,original,candidate in zip(('in','out'),self.texts,changed):
                    expected=dimensions(original)
                    if meta['role']==role:
                        dims=list(expected[meta['name']])
                        dims[0 if meta['param']=='W' else 1]=vector[i]
                        expected[meta['name']]=tuple(dims)
                    self.assertEqual(dimensions(candidate),expected)
                    refreshed=refresh_netlist_junctions(candidate,role)
                    self.assertEqual(dimensions(refreshed),expected)
                    # Every explicit tee pin inherits its incident MLIN width.
                    widths={}
                    for line in refreshed.splitlines():
                        if line.startswith('MLIN:'):
                            fields=line.split();w=float(re.search(r'\bW=([\d.]+)',line)[1])
                            for node in fields[1:3]: widths[node]=w
                    for line in refreshed.splitlines():
                        if line.startswith('MTEE_ADS:'):
                            for pin,node in enumerate(line.split()[1:4],1):
                                if node in widths:
                                    self.assertEqual(float(re.search(rf'W{pin}=([\d.]+)',line)[1]),widths[node])

    def test_bad_vector_or_missing_component_fails_before_simulation(self):
        t=self.interface
        with self.assertRaises(ValueError):
            _inject_vector_to_netlists(t['x0'][:-1],t['var_meta'],*self.texts)
        meta=[dict(t['var_meta'][0],name='missing')]
        with self.assertRaises(ValueError):
            _inject_vector_to_netlists([1.0],meta,*self.texts)


if __name__=='__main__':
    unittest.main()
