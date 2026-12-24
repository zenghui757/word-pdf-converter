# -*- coding: utf-8 -*-
"""common.py —— 常量、控制台输出、程序/数据目录、安装记录、已知文件夹"""
import argparse
import ctypes
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from ctypes import wintypes

try:
    import winreg
except ImportError:          # 非 Windows 环境
    winreg = None

APP_NAME = "Word PDF转换器"
APP_VERSION = "3.5"
APP_ID = "WordPDFConverter"

DEP_PACKAGES = ("pywin32", "pypdf")
MIN_PYTHON = (3, 8)
LAUNCHER_NAME = "启动.bat"
UNINSTALLER_NAME = "一键卸载.bat"

# Windows 已知文件夹：桌面 / 开始菜单「程序」
_FOLDER_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"
_FOLDER_PROGRAMS = "{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}"

# 快捷方式图标：系统 shell32 的通用程序图标
SHELL_ICON = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                          "System32", "shell32.dll") + ",13"

UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\%s" % APP_ID


# ----------------------------------------------------------------------
# 控制台输出（中文在 GBK 控制台和 UTF-8 控制台都能正常显示）
# ----------------------------------------------------------------------
def _setup_console():
    try:
        is_tty = sys.stdout.isatty()
    except Exception:
        is_tty = False
    if not is_tty:
        # 输出被重定向（管道/文件）：统一用 UTF-8，避免中文乱码
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        return
    try:
        enc = (os.device_encoding(sys.stdout.fileno()) or "").lower()
    except Exception:
        enc = ""
    if "utf-8" in enc or "utf8" in enc:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_setup_console()


def _decode(data):
    """把子进程输出解码成文本（pip 在中文系统上可能输出 GBK）。"""
    if not data:
        return ""
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


# ----------------------------------------------------------------------
# 路径
# ----------------------------------------------------------------------
def app_dir():
    """程序所在目录（本文件在 wpc_install/ 包内，上一级才是程序根目录）。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir():
    """用户数据目录（安装记录放这里，不污染程序目录）。"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_ID)
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass
    return path


def record_path():
    return os.path.join(data_dir(), "install_record.json")


def load_record():
    """读取安装记录（不存在/损坏时返回 {}）。"""
    try:
        with open(record_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_record(data):
    try:
        with open(record_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _known_folder(folder_id):
    """读取 Windows 已知文件夹的真实路径；失败返回 None。"""
    try:
        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD),
                        ("Data4", (ctypes.c_byte * 8))]

        raw = uuid.UUID(folder_id).bytes
        guid = _GUID(
            int.from_bytes(raw[0:4], "big"),
            int.from_bytes(raw[4:6], "big"),
            int.from_bytes(raw[6:8], "big"),
            (ctypes.c_byte * 8)(*[b - 256 if b > 127 else b
                                  for b in raw[8:16]]))
        buf = ctypes.wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(guid), 0, 0, ctypes.byref(buf)) == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return None


def desktop_dir():
    path = _known_folder(_FOLDER_DESKTOP)
    if path:
        return path
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Desktop"), os.path.join(home, "桌面")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Desktop")


def programs_dir():
    """开始菜单 → 程序（物理路径固定为 Programs，显示名会被本地化）。"""
    path = _known_folder(_FOLDER_PROGRAMS)
    if path:
        return path
    appdata = os.environ.get("APPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu",
                        "Programs")


def shortcut_paths():
    """本次安装会创建/删除的快捷方式路径。"""
    base = app_dir()
    return {
        "launcher": os.path.join(base, LAUNCHER_NAME),
        "desktop": os.path.join(desktop_dir(), APP_NAME + ".lnk"),
        "start_menu": os.path.join(programs_dir(), APP_NAME, APP_NAME + ".lnk"),
    }


