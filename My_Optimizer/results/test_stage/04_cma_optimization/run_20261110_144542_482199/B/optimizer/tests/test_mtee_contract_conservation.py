import sys
import os
import unittest
from pathlib import Path

# 添加 My_Optimizer/core 到路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'core'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from circuit_graph import CircuitGraph, ComponentNode, NetNode
from ads_translator import ADSNetlistTranslator
from network_contract import junctions, validate_graph_junctions, graph_from_netlist
from board_geometry import network_layout, validate_geometry


class TestMTEEContractConservation(unittest.TestCase):
    def test_mtee_length_conservation(self):
        """测试 MTEE 三通微带长度严格守恒，绝无 W3/2 扣减"""
        g = CircuitGraph('TestMTEEConservation')
        # 构建主干和支路
        # P1 -> TL1 (L=1.5mm, W=1.66mm) -> J0 -> TL2 (L=1.5mm, W=1.66mm) -> P2
        # J0 -> TL_stub (L=6.0mm, W=1.5mm)
        for net in ('n_in', 'n_mid', 'n_out', 'n_stub_end'):
            g.add_net(NetNode(net))
        g.add_component(ComponentNode('P_Drain', 'Port', {'Z0': 50.0}))
        g.connect('P_Drain', 'n_in')
        
        g.add_component(ComponentNode('TL1', 'TL', {'W': 1.66, 'L': 1.50}))
        g.connect('TL1', 'n_in')
        g.connect('TL1', 'n_mid')

        g.add_component(ComponentNode('TL2', 'TL', {'W': 1.66, 'L': 1.50}))
        g.connect('TL2', 'n_mid')
        g.connect('TL2', 'n_out')

        g.add_component(ComponentNode('P_RF_Out', 'Port', {'Z0': 50.0}))
        g.connect('P_RF_Out', 'n_out')

        # 偏置支路
        g.add_component(ComponentNode('TL_bias', 'TL', {'W': 0.85, 'L': 15.0}))
        g.connect('TL_bias', 'n_in')
        g.add_net(NetNode('n_vdd'))
        g.connect('TL_bias', 'n_vdd')
        g.add_component(ComponentNode('P_VDD', 'Port', {'Z0': 50.0}))
        g.connect('P_VDD', 'n_vdd')

        # 谐波支路
        g.add_component(ComponentNode('TL_sis_stub_1', 'TL', {'W': 1.50, 'L': 6.00, 'layout_side': -1}))
        g.connect('TL_sis_stub_1', 'n_mid')
        g.connect('TL_sis_stub_1', 'n_stub_end')

        # 1. 验证生成网表中的标称长度
        trans = ADSNetlistTranslator()
        netlist = trans.generate_elements(g)
        self.assertIn('L=1.500000 mm', netlist)
        self.assertIn('L=6.000000 mm', netlist)
        # 确保没有扣除 1.5/2 = 0.75 变成 0.75mm
        self.assertNotIn('L=0.750000 mm', netlist)

        # 2. 验证 graph_from_netlist 反向解析长度保持 1.5mm 和 6.0mm
        full_netlist = trans.generate_sparam_netlist(g)
        g_parsed = graph_from_netlist(full_netlist, role='out')
        self.assertAlmostEqual(g_parsed.components['TL1'].params['L'], 1.50, places=5)
        self.assertAlmostEqual(g_parsed.components['TL2'].params['L'], 1.50, places=5)
        self.assertAlmostEqual(g_parsed.components['TL_sis_stub_1'].params['L'], 6.00, places=5)

        # 3. 验证版图几何有效性
        layout = validate_geometry(g, role='out')
        self.assertTrue(len(layout['polygons']) >= 1)

    def test_mcross_four_port_conservation(self):
        """测试 MSCROSS 四端口十字接头生成与解析"""
        g = CircuitGraph('TestMCROSSConservation')
        for net in ('n_in', 'n_mid', 'n_out', 'n_stub1', 'n_stub2', 'n_vdd'):
            g.add_net(NetNode(net))
        g.add_component(ComponentNode('P_Drain', 'Port', {'Z0': 50.0}))
        g.connect('P_Drain', 'n_in')

        g.add_component(ComponentNode('TL_bias', 'TL', {'W': 0.85, 'L': 15.0}))
        g.connect('TL_bias', 'n_in')
        g.connect('TL_bias', 'n_vdd')
        g.add_component(ComponentNode('P_VDD', 'Port', {'Z0': 50.0}))
        g.connect('P_VDD', 'n_vdd')

        g.add_component(ComponentNode('TL1', 'TL', {'W': 1.66, 'L': 2.00}))
        g.connect('TL1', 'n_in')
        g.connect('TL1', 'n_mid')

        g.add_component(ComponentNode('TL2', 'TL', {'W': 1.66, 'L': 2.00}))
        g.connect('TL2', 'n_mid')
        g.connect('TL2', 'n_out')

        g.add_component(ComponentNode('P_RF_Out', 'Port', {'Z0': 50.0}))
        g.connect('P_RF_Out', 'n_out')

        # 对向双支路 (CROSS)
        g.add_component(ComponentNode('TL_sis_stub_1', 'TL', {'W': 1.50, 'L': 5.50, 'layout_side': 1}))
        g.connect('TL_sis_stub_1', 'n_mid')
        g.connect('TL_sis_stub_1', 'n_stub1')

        g.add_component(ComponentNode('TL_sis_stub_2', 'TL', {'W': 1.50, 'L': 6.50, 'layout_side': -1}))
        g.connect('TL_sis_stub_2', 'n_mid')
        g.connect('TL_sis_stub_2', 'n_stub2')

        # 检查接头识别
        juncs = junctions(g)
        cross_juncs = [j for j in juncs if j.get('type') == 'CROSS']
        self.assertEqual(len(cross_juncs), 1)
        self.assertEqual(len(cross_juncs[0]['branches']), 2)

        # 验证网表输出包含 MSCROSS
        trans = ADSNetlistTranslator()
        netlist = trans.generate_elements(g)
        self.assertTrue(any('MSCROSS:Cross_' in line for line in netlist.splitlines()))

        # 验证反向解析
        full_net = trans.generate_sparam_netlist(g)
        g_parsed = graph_from_netlist(full_net, role='out')
        self.assertIn('TL_sis_stub_1', g_parsed.components)
        self.assertIn('TL_sis_stub_2', g_parsed.components)

        # 验证版图铜箔生成
        layout = validate_geometry(g, role='out')
        self.assertTrue(len(layout['polygons']) >= 1)


if __name__ == '__main__':
    unittest.main()
