# -*- coding: utf-8 -*-
"""Forwarding shim to em_fullwave/cstl_contour.py for seamless backward compatibility"""
import os
import sys
import importlib.util

_TARGET_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "em_fullwave", "cstl_contour.py")
_spec = importlib.util.spec_from_file_location("_em_cstl_contour", _TARGET_PATH)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

for _k, _v in _mod.__dict__.items():
    if not _k.startswith("__"):
        globals()[_k] = _v
