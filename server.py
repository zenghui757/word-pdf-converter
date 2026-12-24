# -*- coding: utf-8 -*-
"""server.py —— 兼容入口（原单文件已按职责拆分到 wpc 包）。

现有导入方式保持不变：
    from server import WebApp

模块位置见 wpc/：constants / paths / settings / uploads / worker / handler / app。
"""
from wpc.app import WebApp  # noqa: F401
from wpc.paths import ensure_output_dir  # noqa: F401

__all__ = ["WebApp", "ensure_output_dir"]
