#!/usr/bin/env python3
"""Console entrypoint dispatcher for NanoVideoBanano CLI tools."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path


def _dispatch(module_name: str) -> None:
    scripts_dir = str(Path(__file__).resolve().parent.parent / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    mod = importlib.import_module(module_name)
    mod.main()


def init_main() -> None:
    _dispatch("init_project")


def tts_main() -> None:
    _dispatch("tts_engine")


def depth_main() -> None:
    _dispatch("depth_engine")


def bgm_main() -> None:
    _dispatch("bgm_engine")


def sfx_main() -> None:
    _dispatch("sfx_engine")


def preflight_main() -> None:
    _dispatch("preflight")


def verify_main() -> None:
    _dispatch("verify_project")


def render_main() -> None:
    _dispatch("render_video")


def studio_main() -> None:
    _dispatch("studio_ui")
