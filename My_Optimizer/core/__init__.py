# -*- coding: utf-8 -*-
"""
Core algorithm engine package (算法内核包)
只包含图论结构、物理自生长算子与核心仿真调度。
将实际使用的 em_fullwave 与 tools 纳入搜索路径；旧目标目录不再作为导入兜底。
"""
import os
import sys

_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
_OPT_DIR = os.path.dirname(_CORE_DIR)
_EM_DIR = os.path.join(_OPT_DIR, "em_fullwave")
_TOOLS_DIR = os.path.join(_OPT_DIR, "tools")

for _d in (_EM_DIR, _TOOLS_DIR):
    if os.path.isdir(_d) and _d not in sys.path:
        sys.path.append(_d)
