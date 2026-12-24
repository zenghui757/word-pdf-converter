# -*- coding: utf-8 -*-
"""installer.py —— 兼容入口（原单文件逻辑已拆分到 wpc_install 包）。

对外仍保持原来的用法：
    import installer; installer.install() / installer.uninstall() / installer.status()
    python installer.py install | uninstall | status
"""
import sys

from wpc_install.cli import main  # noqa: F401
from wpc_install.flow import install, status, uninstall  # noqa: F401

__all__ = ["install", "uninstall", "status", "main"]

if __name__ == "__main__":
    sys.exit(main())
