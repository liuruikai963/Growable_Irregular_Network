"""Entry for verified power-sweep figures; forwards the stage4 plotter CLI."""
from pathlib import Path
import runpy

if __name__=='__main__':
    runpy.run_path(str(Path(__file__).resolve().parents[4]/'My_Optimizer/core/stage4_plotter.py'),run_name='__main__')
