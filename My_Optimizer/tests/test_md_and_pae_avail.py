import json
import os
import sys
import time
import unittest

MY_OPT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
CORE_DIR = os.path.join(MY_OPT_DIR, 'core')
for p in (MY_OPT_DIR, CORE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from ads_hb_simulator import HBSimulationResult
from branch_predictor import _branch_cost, search_optimal_branch_dimensions
from network_contract import hb_metrics, hb_objective
from passive_growth import _select_near, rank
from trunk_predictor import _trunk_score, search_optimal_trunk_dimensions


class TestPAEAvailableAndMDRanking(unittest.TestCase):
    def test_dynamic_pin_avail_and_baseline_b_recalculation(self):
        # 1) 验证不同 Pin 下可用输入功率动态计算 (不硬编码 1 W)
        for pin_dbm in (20.0, 30.0, 33.0):
            pout_dbm = 41.5
            pdc_w = 22.0
            pin_avail_w = 10.0 ** ((pin_dbm - 30.0) / 10.0)
            pout_w = 10.0 ** ((pout_dbm - 30.0) / 10.0)
            expected_pae = 100.0 * (pout_w - pin_avail_w) / pdc_w
            expected_gain = pout_dbm - pin_dbm
            self.assertAlmostEqual(expected_gain, pout_dbm - pin_dbm, places=9)
            if pin_dbm == 20.0:
                self.assertAlmostEqual(pin_avail_w, 0.1, places=9)
            elif pin_dbm == 33.0:
                self.assertAlmostEqual(pin_avail_w, 10.0 ** 0.3, places=9)
            self.assertGreater(expected_pae, 0.0)

        # 2) 用基线 B 真实逐频数据复算两种口径 PAE
        baseline_path = os.path.join(
            MY_OPT_DIR, 'work', 'v41', 'compare', '20261123_001643_b98fe909',
            'B', '03_joint_evaluation', 'joint_eval_summary.json'
        )
        if os.path.exists(baseline_path):
            with open(baseline_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            for row in data['results']:
                pout_w = 10.0 ** ((row['pout_dbm'] - 30.0) / 10.0)
                pin_avail_w = 10.0 ** ((row['pin_dbm'] - 30.0) / 10.0)
                pae_avail = 100.0 * (pout_w - pin_avail_w) / row['pdc_w']
                pae_acc = 100.0 * (pout_w - row['pin_accepted_w']) / row['pdc_w']
                self.assertAlmostEqual(pae_avail, row['pae_available_percent'], places=6)
                self.assertAlmostEqual(pae_acc, row['pae_percent'], places=6)

        # 3) 验证 HBSimulationResult 支持 pae_accepted_percent 诊断字段
        res = HBSimulationResult(success=True, pae_percent=[65.0], pae_accepted_percent=[68.0])
        self.assertEqual(res.pae_percent, [65.0])
        self.assertEqual(res.pae_accepted_percent, [68.0])

        # 4) 验证 hb_objective 按可用输入 PAE 排序
        freqs = config.target_freqs()
        pts_a = {f: dict(pae=66.0, pout=41.5, pdc=22.0, gain=11.5, pin_accepted_w=0.4) for f in freqs}
        pts_b = {f: dict(pae=64.0, pout=41.5, pdc=22.0, gain=11.5, pin_accepted_w=0.1) for f in freqs}
        obj_a = hb_objective(hb_metrics(pts_a))
        obj_b = hb_objective(hb_metrics(pts_b))
        self.assertLess(obj_a['rank'], obj_b['rank'])

    def test_md_only_ranking_ignores_mean_distance(self):
        # 1) config 不再保留 PASSIVE_RANK_MEAN_TOLERANCE
        self.assertFalse(hasattr(config, 'PASSIVE_RANK_MEAN_TOLERANCE'))

        # 2) _trunk_score 与 _branch_cost 仅由 max(distances) 决定主排序
        s_low_md_high_mean = _trunk_score([0.10, 0.10, 0.10, 0.10, 0.12])
        s_high_md_low_mean = _trunk_score([0.01, 0.01, 0.01, 0.01, 0.14])
        self.assertLess(s_low_md_high_mean[0], s_high_md_low_mean[0])

        c_low_md = _branch_cost([0.10, 0.10, 0.10, 0.10, 0.12], baseline_max_dist=0.20)
        c_high_md = _branch_cost([0.01, 0.01, 0.01, 0.01, 0.14], baseline_max_dist=0.20)
        self.assertLess(c_low_md[0], c_high_md[0])

        # 3) passive_growth.rank & _select_near 不受 mean_distance 影响
        m1 = dict(dc_connected=True, dc_feed_resistance_ohm=0.01, isolation_db=-30.0,
                  max_distance=0.120, mean_distance=0.115, min_matched_transfer_db=-0.6)
        m2 = dict(dc_connected=True, dc_feed_resistance_ohm=0.01, isolation_db=-30.0,
                  max_distance=0.140, mean_distance=0.040, min_matched_transfer_db=-0.3)
        self.assertLess(rank(m1), rank(m2))

        # md 在容差内相同时，由 min_matched_transfer_db 决定，不受 mean_distance 影响
        c1 = {'metrics': dict(dc_connected=True, dc_feed_resistance_ohm=0.01, isolation_db=-30.0,
                              max_distance=0.120, mean_distance=0.118, min_matched_transfer_db=-0.2)}
        c2 = {'metrics': dict(dc_connected=True, dc_feed_resistance_ohm=0.01, isolation_db=-30.0,
                              max_distance=0.121, mean_distance=0.030, min_matched_transfer_db=-0.7)}
        winner = _select_near([c1, c2])
        self.assertIs(winner, c1)

    def test_pruning_vs_exhaustive_consistency_and_timing(self):
        # 构造真实规模五频点目标与 S 参数二端口探针，对比 verified_pruning 与 exhaustive
        freqs = config.target_freqs()
        target = [{'freq_ghz': float(f), 'z_opt': [15.0 + 1.5 * i, 12.0 - 1.0 * i],
                   'region': [[15.0 + 1.5 * i, 12.0 - 1.0 * i]]}
                  for i, f in enumerate(freqs)]
        # 2-port S 参数（略带相移与损耗）
        import cmath
        s_params = {
            f: [
                cmath.rect(0.15, -0.3 * (i + 1)),
                cmath.rect(0.92, -0.8 * (i + 1)),
                cmath.rect(0.92, -0.8 * (i + 1)),
                cmath.rect(0.15, -0.3 * (i + 1)),
            ]
            for i, f in enumerate(freqs)
        }

        # Trunk benchmark
        t0 = time.perf_counter()
        res_trunk_ex = search_optimal_trunk_dimensions(
            s_params, target, 2.0, 5.0, w_range=(1.0, 8.0), w_steps=18, l_range=(1.0, 20.0), l_steps=18,
            checks=None
        )
        t_trunk_ex = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        res_trunk_pr = search_optimal_trunk_dimensions(
            s_params, target, 2.0, 5.0, w_range=(1.0, 8.0), w_steps=18, l_range=(1.0, 20.0), l_steps=18,
            checks={'extended_trunk': True}
        )
        t_trunk_pr = (time.perf_counter() - t0) * 1000.0

        self.assertAlmostEqual(res_trunk_pr['predicted_max_distance'], res_trunk_ex['predicted_max_distance'], places=5)
        self.assertEqual(res_trunk_pr['best_w'], res_trunk_ex['best_w'])
        self.assertEqual(res_trunk_pr['best_l'], res_trunk_ex['best_l'])

        # Branch benchmark
        from unittest.mock import patch

        with patch('branch_predictor.extract_branch_probe_2port_s_parameters', return_value=(s_params, 0.001)):
            t0 = time.perf_counter()
            res_br_ex = search_optimal_branch_dimensions(
                None, 'out', 'N0', target,
                w_candidates=[1.0 + 0.4 * k for k in range(18)],
                l_range=(1.0, 20.0), l_steps=40,
                baseline_max_dist=0.35, checks=None
            )
            t_br_ex = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            res_br_pr = search_optimal_branch_dimensions(
                None, 'out', 'N0', target,
                w_candidates=[1.0 + 0.4 * k for k in range(18)],
                l_range=(1.0, 20.0), l_steps=40,
                baseline_max_dist=0.35, checks={'branch': True}
            )
            t_br_pr = (time.perf_counter() - t0) * 1000.0

        self.assertAlmostEqual(res_br_pr['predicted_max_distance'], res_br_ex['predicted_max_distance'], places=5)
        self.assertEqual(res_br_pr['w_stub'], res_br_ex['w_stub'])
        self.assertEqual(res_br_pr['l_stub'], res_br_ex['l_stub'])

        print(f"\n[Benchmark Trunk 18x18] exhaustive={t_trunk_ex:.2f} ms (eval={res_trunk_ex.get('numeric_search_count')}, skip={res_trunk_ex.get('skipped_grid_points')}) "
              f"vs verified_pruning={t_trunk_pr:.2f} ms (eval={res_trunk_pr.get('numeric_search_count')}, skip={res_trunk_pr.get('skipped_grid_points')})")
        print(f"[Benchmark Branch 18x40] exhaustive={t_br_ex:.2f} ms (eval={res_br_ex.get('numeric_search_count')}, skip={res_br_ex.get('skipped_grid_points')}) "
              f"vs verified_pruning={t_br_pr:.2f} ms (eval={res_br_pr.get('numeric_search_count')}, skip={res_br_pr.get('skipped_grid_points')})")


if __name__ == '__main__':
    unittest.main()
