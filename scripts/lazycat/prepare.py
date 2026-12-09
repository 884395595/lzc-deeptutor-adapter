#!/usr/bin/env python3
"""Compatibility entry point for the fingerprinted LazyCat build recipe."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).resolve().parents[2] / "lazycat/ci/prepare.py"), run_name="__main__")
