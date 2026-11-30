"""阶段一：围绕 load-pull 目标独立生长输出无源网络。"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'core'))
import config
from passive_growth import run_stage


def run_output_evolution(out_dir=None, version=None, *, target_path=None, smith_mode=None, calibration_path=None):
    return run_stage('out',out_dir=out_dir,version=version,target_path=target_path,
                     smith_mode=smith_mode,calibration_path=calibration_path)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description='输出无源网络生长')
    parser.add_argument('--version',default=config.ALGORITHM_VERSION)
    parser.add_argument('--out-dir',default=None)
    parser.add_argument('--load-target', help='版本化输出负载牵引 JSON')
    parser.add_argument('--smith-mode', choices=('exhaustive','order_only','verified_pruning'))
    parser.add_argument('--direction-calibration')
    args=parser.parse_args()
    if (args.load_target or args.smith_mode or args.direction_calibration) and not args.out_dir:
        parser.error('对照实验需要 --out-dir 指向独立结果目录')
    run_output_evolution(out_dir=args.out_dir,version=args.version,target_path=args.load_target,
                         smith_mode=args.smith_mode,calibration_path=args.direction_calibration)
