# -*- coding: utf-8 -*-
"""Forwarding shim to tools/circuit_schematic_renderer.py for seamless backward compatibility"""
import os
import sys
import importlib.util

_TARGET_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "circuit_schematic_renderer.py")
_spec = importlib.util.spec_from_file_location("_tools_circuit_schematic_renderer", _TARGET_PATH)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

for _k, _v in _mod.__dict__.items():
    if not _k.startswith("__"):
        globals()[_k] = _v
