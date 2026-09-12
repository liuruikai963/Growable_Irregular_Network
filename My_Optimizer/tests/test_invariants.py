# -*- coding: utf-8 -*-
"""
My_Optimizer —— 图拓扑不变量核心校验单元测试
运行本测试验证: I_DC-Pass (供电低阻)、I_DC-Block (高压隔直)、I_RF-Bypass (电源旁路)
"""
import sys, os
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(CURRENT_DIR)
CORE_DIR = os.path.join(BASE_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from circuit_graph import CircuitGraph, ComponentNode, NetNode, create_3port_skeleton

print("=" * 65)
print("  My_Optimizer —— 三端口图拓扑不变量核心约束校验")
print("=" * 65)

# Case 1: 合法骨架
print("\n[Case 1] 校验合法 3-Port 骨架...")
g = create_3port_skeleton()
v_bp, msg_bp = g.is_valid_bipartite()
v_inv, msg_inv, m = g.check_topological_invariants()
assert v_bp and v_inv
print(f"  结果: ✅ PASS! 直流内阻: {m['R_dc_Ohm']:.4f} Ω (< 0.3 Ω)")

# Case 2: 破坏 I_DC-Block
print("\n[Case 2] 模拟破坏隔直 (高压直通输出端)...")
g2 = g.clone()
g2.components["C_Block"].is_locked = False
g2.remove_component("C_Block")
tl_s = ComponentNode("TL_short", "TL", params={"W": 1.0, "L": 1.0})
g2.add_component(tl_s)
g2.connect("TL_short", "N_main_rf")
g2.connect("TL_short", "N_rf_out")
v_inv2, msg_inv2, _ = g2.check_topological_invariants()
assert not v_inv2 and "I_DC-Block" in msg_inv2
print(f"  结果: ✅ PASS! (精准拦截: {msg_inv2})")

# Case 3: 破坏 I_DC-Pass
print("\n[Case 3] 模拟偏置断路 (芯片断电)...")
g3 = g.clone()
g3.remove_component("TL_bias")
v_inv3, msg_inv3, _ = g3.check_topological_invariants()
assert not v_inv3 and "I_DC-Pass" in msg_inv3
print(f"  结果: ✅ PASS! (精准拦截: {msg_inv3})")

# Case 4: 破坏 I_RF-Bypass
print("\n[Case 4] 模拟电源端未旁路接地...")
g4 = g.clone()
g4.components["C_Bypass"].is_locked = False
g4.remove_component("C_Bypass")
v_inv4, msg_inv4, _ = g4.check_topological_invariants()
assert not v_inv4 and "I_RF-Bypass" in msg_inv4
print(f"  结果: ✅ PASS! (精准拦截: {msg_inv4})")

print("\n" + "=" * 65)
print("  🎉 4 组不变量测试全部 100% 通过！底层硬约束引擎工作完美！")
print("=" * 65)
