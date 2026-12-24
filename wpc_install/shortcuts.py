# -*- coding: utf-8 -*-
"""shortcuts.py —— Windows 快捷方式（.lnk）创建/删除/校验"""
import os
import subprocess
import sys

from wpc_install.common import SHELL_ICON, app_dir


# ----------------------------------------------------------------------
# 快捷方式
# ----------------------------------------------------------------------
def _ps_quote(text):
    return str(text).replace("'", "''")


def create_shortcut(lnk_path, target, workdir=None, description="",
                    icon=SHELL_ICON):
    """创建 .lnk 快捷方式。

    优先用 pywin32（WScript.Shell），失败退回 PowerShell。
    返回 (ok, error)。
    """
    parent = os.path.dirname(lnk_path)
    if parent:
        try:
            os.makedirs(parent, exist_ok=True)
        except Exception as e:
            return False, "无法创建目录：%s" % e

    errors = []
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        sc = shell.CreateShortcut(lnk_path)
        sc.TargetPath = target
        sc.WorkingDirectory = workdir or os.path.dirname(target)
        if description:
            sc.Description = description
        if icon:
            sc.IconLocation = icon
        sc.save()
        if os.path.isfile(lnk_path):
            return True, ""
        errors.append("pywin32：快捷方式未生成")
    except Exception as e:
        errors.append("pywin32：%s" % e)

    ps = ["$ErrorActionPreference='Stop';",
          "$ws=New-Object -ComObject WScript.Shell;",
          "$sc=$ws.CreateShortcut('%s');" % _ps_quote(lnk_path),
          "$sc.TargetPath='%s';" % _ps_quote(target),
          "$sc.WorkingDirectory='%s';"
          % _ps_quote(workdir or os.path.dirname(target))]
    if description:
        ps.append("$sc.Description='%s';" % _ps_quote(description))
    if icon:
        ps.append("$sc.IconLocation='%s';" % _ps_quote(icon))
    ps.append("$sc.Save();")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                        "-Command", " ".join(ps)],
                       check=True, capture_output=True, timeout=60)
        if os.path.isfile(lnk_path):
            return True, ""
        errors.append("PowerShell：快捷方式未生成")
    except Exception as e:
        errors.append("PowerShell：%s" % e)
    return False, "；".join(errors)


def remove_shortcut(lnk_path):
    """删除快捷方式文件；返回是否删掉了东西。"""
    try:
        if lnk_path and os.path.isfile(lnk_path):
            os.remove(lnk_path)
            return True
    except Exception:
        pass
    return False


def _same_path(a, b):
    try:
        return os.path.normcase(os.path.abspath(a)) == \
            os.path.normcase(os.path.abspath(b))
    except Exception:
        return False


def shortcut_target(lnk_path):
    """读取 .lnk 的目标路径；读不到返回空字符串。"""
    if not lnk_path or not os.path.isfile(lnk_path):
        return ""
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        return str(shell.CreateShortcut(lnk_path).TargetPath or "")
    except Exception:
        return ""


def shortcut_ok(lnk_path, launcher):
    """快捷方式存在，且（能读出目标时）指向当前这份程序。"""
    if not os.path.isfile(lnk_path):
        return False
    target = shortcut_target(lnk_path)
    if not target:
        return True          # 读不到目标时按“存在即已安装”处理
    return _same_path(target, launcher)
