# -*- coding: utf-8 -*-
"""engines.py —— 探测本机渲染引擎（仅安装时提示用）"""


# ----------------------------------------------------------------------
# 渲染引擎探测（安装时只做提示）
# ----------------------------------------------------------------------
def detect_engines():
    """探测本机可用的渲染引擎；返回 [{id, name, version}]。"""
    try:
        import win32com.client
    except Exception:
        return []
    found = []
    for prog_id, name in (("Word.Application", "Microsoft Word"),
                           ("KWPS.Application", "WPS 文字"),
                           ("Kwps.Application", "WPS 文字")):
        try:
            app = win32com.client.DispatchEx(prog_id)
            app.Visible = False
            app.DisplayAlerts = False
            app.AutomationSecurity = 3
            version = app.Version
            app.Quit(SaveChanges=0)
        except Exception:
            continue
        label = name if not any(f["name"] == name for f in found) \
            else name + "（兼容模式）"
        found.append({"id": prog_id, "name": label, "version": str(version)})
    return found
