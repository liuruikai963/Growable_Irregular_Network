import json

with open('My_Optimizer/runs/joint_cma/cma_evaluation_history.jsonl', encoding='utf-8', errors='ignore') as f:
    base = json.loads(f.readline())

print("=== v36 CMA 优化前（Stage 1 输出网络 + Stage 2 输入网络 自生长原生大信号 HB 仿真真值）===")
print("Freq(GHz) |  PAE (%)  | Pout(dBm) | Gain(dB) |   Pdc(W)  |  DE (%)  | Pin_acc(W)")
print("-" * 75)
for freq in ['2.6', '2.95', '3.3', '3.65', '4.0']:
    d = base['res'][freq]
    f = float(freq)
    print(f"  {f:4.2f}    |  {d['pae']:6.2f}%  |  {d['pout']:6.2f}   |  {d['gain']:5.2f}   |  {d['pdc']:6.2f}   |  {d['de']:5.2f}%  |   {d['pin_accepted_w']:5.3f}")

print("-" * 75)
print(f"平均指标: PAE = {base['pae_mean']:5.2f}%, 最低 PAE = {base['pae_min']:5.2f}%, 最低 Pout = {base['pout_min']:5.2f} dBm, 最高 Pout = {base['pout_max']:5.2f} dBm")
