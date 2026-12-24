# -*- coding: utf-8 -*-
"""registry.py —— 控制面板「程序和功能」卸载登记项（HKCU）"""
import os
import time

try:
    import winreg
except ImportError:          # 非 Windows 环境
    winreg = None

from wpc_install.common import (APP_NAME, APP_VERSION, SHELL_ICON,
                                UNINSTALLER_NAME, UNINSTALL_KEY, app_dir,
                                data_dir)
from wpc_install.shortcuts import _same_path


# ----------------------------------------------------------------------
# 注册表（「程序和功能」里的卸载项）
# ----------------------------------------------------------------------
def registry_exists():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY):
            return True
    except OSError:
        return False


def registry_matches_app():
    """登记项存在，且登记的是当前这份程序（防止旧文件夹挪走后误判“已安装”）。"""
    if winreg is None or not registry_exists():
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            location = winreg.QueryValueEx(key, "InstallLocation")[0]
    except OSError:
        return False
    if not location:
        return False
    return _same_path(location, app_dir())


def write_uninstall_entry():
    """登记卸载项；返回 (ok, error)。"""
    if winreg is None:
        return False, "当前系统不支持注册表操作"
    uninstaller = os.path.join(app_dir(), UNINSTALLER_NAME)
    values = {
        "DisplayName": (winreg.REG_SZ, APP_NAME),
        "DisplayVersion": (winreg.REG_SZ, APP_VERSION),
        "Publisher": (winreg.REG_SZ, "本机工具"),
        "InstallLocation": (winreg.REG_SZ, app_dir()),
        "InstallDate": (winreg.REG_SZ, time.strftime("%Y%m%d")),
        "UninstallString": (winreg.REG_SZ,
                            'cmd.exe /c ""%s""' % uninstaller),
        "QuietUninstallString": (winreg.REG_SZ,
                                 'cmd.exe /c ""%s" --yes"' % uninstaller),
        "DisplayIcon": (winreg.REG_SZ, SHELL_ICON),
        "NoModify": (winreg.REG_DWORD, 1),
        "NoRepair": (winreg.REG_DWORD, 1),
        "EstimatedSize": (winreg.REG_DWORD, _folder_size_kb(app_dir())),
    }
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0,
                                winreg.KEY_WRITE) as key:
            for name, (typ, val) in values.items():
                winreg.SetValueEx(key, name, 0, typ, val)
        return True, ""
    except Exception as e:
        return False, "写入注册表失败：%s" % e


def remove_uninstall_entry():
    """删除卸载登记项；返回 (ok, error)。"""
    if winreg is None:
        return True, ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE) as key:
            while True:
                try:
                    name, _, _ = winreg.EnumValue(key, 0)
                except OSError:
                    break
                try:
                    winreg.DeleteValue(key, name)
                except OSError:
                    break
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
        return True, ""
    except FileNotFoundError:
        return True, ""
    except OSError as e:
        return False, "删除注册表失败：%s" % e


def _folder_size_kb(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return max(1, total // 1024)
