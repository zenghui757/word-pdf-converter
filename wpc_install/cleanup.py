# -*- coding: utf-8 -*-
"""cleanup.py —— 清理配置缓存、检测运行状态、卸载后的延迟自删脚本"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

from wpc_install.common import app_dir


# ----------------------------------------------------------------------
# 清理
# ----------------------------------------------------------------------
def clean_app_data(log=print, exclude=None):
    """删除配置、缓存与本次会话的临时目录。

    exclude 里的路径会被跳过（例如正在运行的程序自己的会话目录）。
    """
    skip = {os.path.normcase(os.path.abspath(p)) for p in (exclude or [])}
    base = app_dir()
    removed = []
    for name in ("config.json",):
        path = os.path.join(base, name)
        if os.path.isfile(path):
            try:
                os.remove(path)
                removed.append(name)
            except OSError:
                pass
    cache = os.path.join(base, "__pycache__")
    if os.path.isdir(cache):
        shutil.rmtree(cache, ignore_errors=True)
        removed.append("__pycache__")
    tmp_root = tempfile.gettempdir()
    for path in glob.glob(os.path.join(tmp_root, "quprint_*")):
        if not os.path.isdir(path):
            continue
        if os.path.normcase(os.path.abspath(path)) in skip:
            continue
        shutil.rmtree(path, ignore_errors=True)
        removed.append(os.path.basename(path))
    if removed:
        log("      已清理：%s" % "、".join(removed[:6])
            + ("…" if len(removed) > 6 else ""))
    return removed


def is_app_running():
    """本副本的工具是否正在运行（正在运行时不删程序文件夹）。"""
    try:
        import json
        import urllib.request
        with urllib.request.urlopen("http://127.0.0.1:8790/health",
                                    timeout=1) as r:
            if r.status != 200:
                return False
            try:
                data = json.loads(r.read().decode("utf-8", "replace"))
            except Exception:
                return False
        run_dir = data.get("dir") or ""
        if not run_dir:
            return True
        # 端口上跑的是别的副本（同一端口被另一份程序占用）→ 不算本副本在运行
        return os.path.normcase(os.path.abspath(run_dir)) == \
            os.path.normcase(os.path.abspath(app_dir()))
    except Exception:
        return False


def schedule_self_delete(folder):
    """延迟删除程序文件夹。

    用一个临时 PowerShell 脚本做「等待 + 反复重试」：卸载窗口可能还开着，
    文件被占用时删不掉，等窗口关掉后重试即可删干净。
    用 PowerShell 而不是 cmd，是因为程序路径里可能有中文，
    PowerShell 读 UTF-8(BOM) 脚本不会受控制台代码页影响。
    返回 (ok, error)。
    """
    if not folder or not os.path.isdir(folder):
        return False, "程序文件夹不存在"
    script = os.path.join(tempfile.gettempdir(),
                          "wpdf_uninstall_%d.ps1" % os.getpid())
    body = (
        "$ErrorActionPreference = 'SilentlyContinue'\n"
        "$p = '%s'\n"
        "Start-Sleep -Seconds 3\n"
        "for ($i = 0; $i -lt 60; $i++) {\n"
        "    Remove-Item -LiteralPath $p -Recurse -Force "
        "-ErrorAction SilentlyContinue\n"
        "    if (-not (Test-Path -LiteralPath $p)) { break }\n"
        "    Start-Sleep -Seconds 2\n"
        "}\n"
        "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force "
        "-ErrorAction SilentlyContinue\n"
    ) % folder.replace("'", "''")
    try:
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write(body)
    except Exception as e:
        return False, "无法生成清理脚本：%s" % e
    try:
        flags = 0x08000000          # CREATE_NO_WINDOW
        # 工作目录必须离开待删除目录，否则删不掉自己所在的文件夹
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive",
                          "-ExecutionPolicy", "Bypass", "-File", script],
                         creationflags=flags, close_fds=True,
                         cwd=tempfile.gettempdir())
        return True, ""
    except Exception as e:
        return False, "无法启动清理脚本：%s" % e
