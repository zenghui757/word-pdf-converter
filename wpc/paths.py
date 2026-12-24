# -*- coding: utf-8 -*-
"""paths.py —— Windows 已知文件夹与输出目录校验（纯文件系统逻辑，不依赖 COM）"""
import os


_FOLDER_DOWNLOADS = "{374DE290-123F-4565-9164-39C4925E467B}"
_FOLDER_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


def _known_folder(folder_id):
    """读取 Windows 已知文件夹（Shell KnownFolder）的真实路径；失败返回 None。"""
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_byte * 8)]

        raw = uuid.UUID(folder_id).bytes
        guid = _GUID(
            int.from_bytes(raw[0:4], "big"),
            int.from_bytes(raw[4:6], "big"),
            int.from_bytes(raw[6:8], "big"),
            (ctypes.c_byte * 8)(*[b - 256 if b > 127 else b
                                  for b in raw[8:16]]))
        buf = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(guid), 0, 0, ctypes.byref(buf)) == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return None


def _downloads_dir():
    """本机“下载”文件夹（Shell KnownFolder，中文系统的“下载”也能正确识别）。"""
    path = _known_folder(_FOLDER_DOWNLOADS)
    if path:
        return path
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Downloads"), os.path.join(home, "下载")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Downloads")


def _desktop_dir():
    """本机“桌面”文件夹（Shell KnownFolder，中文系统的“桌面”也能识别）。"""
    path = _known_folder(_FOLDER_DESKTOP)
    if path:
        return path
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Desktop"), os.path.join(home, "桌面")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Desktop")


def _norm_path(path):
    return os.path.normcase(os.path.abspath(path))


def on_desktop(path):
    """path 是否就是桌面本身或桌面下的路径。"""
    try:
        desktop = _norm_path(_desktop_dir())
        target = _norm_path(path)
        return (target == desktop or
                os.path.commonpath([target, desktop]) == desktop)
    except Exception:
        return False


def ensure_output_dir(path):
    """确保输出目录存在；但绝不在桌面上自动新建文件夹。

    返回 (ok, error)。已存在的目录不需要创建，直接可用。
    """
    if os.path.isdir(path):
        return True, ""
    if on_desktop(path):
        return False, (
            "为避免在你的桌面上自动创建新文件夹，本工具不会自动新建：\n%s\n"
            "请先在桌面手动创建该文件夹，或改用其他输出目录。" % path)
    try:
        os.makedirs(path, exist_ok=True)
    except Exception as e:
        return False, "目录无法创建：%s\n(%s)" % (path, e)
    if not os.access(path, os.W_OK):
        return False, "目录不可写：%s" % path
    return True, ""
