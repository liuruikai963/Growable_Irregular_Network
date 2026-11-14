# -*- coding: utf-8 -*-
"""
Load-Pull Analyzer
网格数据结构重塑、等高线生成、全局最大极值点锁定与帕累托折中分析
纯原生 NumPy 实现，零第三方库依赖
"""
import numpy as np
from typing import List, Dict, Tuple

from ads_loadpull_simulator import LoadPullPointResult
import config


class LoadPullAnalyzer:
    """负载牵引数据科学分析器"""
    def __init__(self, results: List[LoadPullPointResult]):
        self.valid_results = [r for r in results if r.success]
        
    def analyze(self) -> Dict:
        """全维度分析并输出极值点与网格数据"""
        if not self.valid_results:
            return {"error": "无有效仿真数据"}

        # 提取离散点坐标与数值
        r_pts = np.array([res.r_load for res in self.valid_results])
        x_pts = np.array([res.x_load for res in self.valid_results])
        
        pae_anchor = np.array([res.pae_at_anchor_pae for res in self.valid_results])
        pout_anchor = np.array([res.pout_at_anchor_pout for res in self.valid_results])
        max_pae_pts = np.array([res.max_pae for res in self.valid_results])
        
        # 1. 寻找极值点
        # (1) 最佳效率阻抗 (在 Pin = 29 dBm 处)
        idx_opt_pae = np.argmax(pae_anchor)
        z_opt_pae = complex(r_pts[idx_opt_pae], x_pts[idx_opt_pae])
        res_opt_pae = self.valid_results[idx_opt_pae]
        
        # (2) 最佳功率阻抗 (在 Pin = 33 dBm 处)
        idx_opt_pout = np.argmax(pout_anchor)
        z_opt_pout = complex(r_pts[idx_opt_pout], x_pts[idx_opt_pout])
        res_opt_pout = self.valid_results[idx_opt_pout]
        
        # (3) 最佳全局峰值效率
        idx_global_max_pae = np.argmax(max_pae_pts)
        z_global_max_pae = complex(r_pts[idx_global_max_pae], x_pts[idx_global_max_pae])
        res_global_max_pae = self.valid_results[idx_global_max_pae]
        
        # (4) 帕累托综合折中点 (PAE >= 70% 且 Pout 最大，或综合加权)
        candidates = []
        for res in self.valid_results:
            score = res.pae_at_anchor_pae * 0.5 + (res.pout_at_anchor_pout - 40.0) * 10.0 * 0.5
            candidates.append((score, res))
        candidates.sort(key=lambda x: x[0], reverse=True)
        res_tradeoff = candidates[0][1]
        z_tradeoff = complex(res_tradeoff.r_load, res_tradeoff.x_load)

        # (5) 历史参考阻抗 Z_ref = 19.666 + j7.542 在云图中的性能评估
        closest_ref_res = min(self.valid_results, 
                              key=lambda res: abs(complex(res.r_load, res.x_load) - config.Z_TARGET_REF))

        # 2. 原生规整网格组织 (无须 scipy)
        r_unique = np.unique(np.round(r_pts, 2))
        x_unique = np.unique(np.round(x_pts, 2))
        r_unique.sort()
        x_unique.sort()
        
        X, Y = np.meshgrid(r_unique, x_unique)
        Z_pae_grid = np.zeros((len(x_unique), len(r_unique)))
        Z_pout_grid = np.zeros((len(x_unique), len(r_unique)))
        
        val_map = {}
        for res in self.valid_results:
            val_map[(round(res.r_load, 2), round(res.x_load, 2))] = (res.pae_at_anchor_pae, res.pout_at_anchor_pout)
            
        for i, y_val in enumerate(x_unique):
            for j, x_val in enumerate(r_unique):
                key = (round(x_val, 2), round(y_val, 2))
                if key in val_map:
                    Z_pae_grid[i, j], Z_pout_grid[i, j] = val_map[key]

        return {
            "r_pts": r_pts,
            "x_pts": x_pts,
            "grid_X": X,
            "grid_Y": Y,
            "grid_PAE": Z_pae_grid,
            "grid_Pout": Z_pout_grid,
            
            "z_opt_pae": z_opt_pae,
            "res_opt_pae": res_opt_pae,
            
            "z_opt_pout": z_opt_pout,
            "res_opt_pout": res_opt_pout,
            
            "z_tradeoff": z_tradeoff,
            "res_tradeoff": res_tradeoff,
            
            "z_global_max_pae": z_global_max_pae,
            "res_global_max_pae": res_global_max_pae,
            
            "closest_ref_res": closest_ref_res
        }
