"""阶段一：围绕 load-pull 目标独立生长输出无源网络。"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'core'))
import config
from passive_growth import run_stage


def run_output_evolution(out_dir=None, version=None):
    return run_stage('out',out_dir=out_dir,version=version)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description='输出无源网络生长')
    parser.add_argument('--version',default=config.ALGORITHM_VERSION)
    parser.add_argument('--out-dir',default=None)
    args=parser.parse_args()
    run_output_evolution(out_dir=args.out_dir,version=args.version)
