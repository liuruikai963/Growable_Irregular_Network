# -*- coding: utf-8 -*-
"""
Core algorithm engine package (算法内核包)
只包含图论结构、物理自生长算子与核心仿真调度。
为了保障历史向后兼容性，动态将 em_fullwave 与 tools 纳入搜索路径，确保旧调用无感平滑迁移。
"""
import os
import sys

_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
_OPT_DIR = os.path.dirname(_CORE_DIR)
_EM_DIR = os.path.join(_OPT_DIR, "em_fullwave")
_TOOLS_DIR = os.path.join(_OPT_DIR, "tools")
_DATA_DIR = os.path.join(_OPT_DIR, "data")

for _d in (_EM_DIR, _TOOLS_DIR, _DATA_DIR):
    if os.path.isdir(_d) and _d not in sys.path:
        sys.path.append(_d)
