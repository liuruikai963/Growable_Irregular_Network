import json

p35 = r'My_Optimizer/work/v29/pre_run_20261105_005431_965527/results/04_em_filleted_validation/output_3port/20261104_022849/em_filleted_summary.json'
p36 = r'My_Optimizer/results/04_em_filleted_validation/output_3port/20261105_025939/em_filleted_summary.json'
v35 = json.load(open(p35, encoding='utf-8', errors='ignore'))
v36 = json.load(open(p36, encoding='utf-8', errors='ignore'))

print('=== 全波 HFSS 终验对比 (v35 vs v36) ===')
for r35, r36 in zip(v35['results'], v36['results']):
    f = r35['freq_ghz']
    pae1, pae2 = r35['pae'], r36['pae']
    pout1, pout2 = r35['pout'], r36['pout']
    g1, g2 = r35['gain'], r36['gain']
    print(f'{f:.2f} GHz | PAE: {pae1:5.2f}% -> {pae2:5.2f}% ({pae2-pae1:+5.2f} pp) | Pout: {pout1:5.2f} -> {pout2:5.2f} ({pout2-pout1:+5.2f} dB) | Gain: {g1:5.2f} -> {g2:5.2f}')

print(f"Mean PAE: {v35['pae_mean']:5.2f}% -> {v36['pae_mean']:5.2f}% ({v36['pae_mean']-v35['pae_mean']:+.2f} pp)")
print(f"Min  PAE: {v35['pae_min']:5.2f}% -> {v36['pae_min']:5.2f}% ({v36['pae_min']-v35['pae_min']:+.2f} pp)")
print(f"Pout min: {v35['pout_min']:5.2f} -> {v36['pout_min']:5.2f} dBm")
