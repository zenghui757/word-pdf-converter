# -*- coding: utf-8 -*-
"""deps.py —— Python 依赖检查/安装/卸载（pywin32、pypdf）"""
import os
import shutil
import subprocess
import sys
import time

from wpc_install.common import DEP_PACKAGES, _decode


# ----------------------------------------------------------------------
# 依赖组件
# ----------------------------------------------------------------------
def dep_installed(pkg):
    """该 Python 包是否已安装。"""
    try:
        from importlib import metadata
        metadata.version(pkg)
        return True
    except Exception:
        return False


def _run_pip(args, timeout=900):
    cmd = [sys.executable, "-m", "pip"] + list(args)
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return proc.returncode, _decode(proc.stdout), _decode(proc.stderr)
    except Exception as e:
        return 1, "", str(e)


def _pywin32_usable():
    """pywin32 装好后，pythoncom / win32com 是否真的能导入。"""
    code = "import pythoncom, win32com.client"
    try:
        proc = subprocess.run([sys.executable, "-c", code],
                              capture_output=True, timeout=120)
        return proc.returncode == 0
    except Exception:
        return False


def _postinstall_script():
    """pywin32 的 postinstall 脚本（pip 装完有时需要跑一次）。"""
    import sysconfig
    cands = []
    try:
        cands.append(sysconfig.get_path("scripts"))
    except Exception:
        pass
    cands.append(os.path.join(os.path.dirname(sys.executable), "Scripts"))
    cands.append(os.path.dirname(sys.executable))
    for base in cands:
        if not base:
            continue
        path = os.path.join(base, "pywin32_postinstall.py")
        if os.path.isfile(path):
            return path
    return None


def install_deps(log=print):
    """安装缺失的依赖；返回 (ok, 本次新装的包列表)。"""
    missing = [p for p in DEP_PACKAGES if not dep_installed(p)]
    if not missing:
        log("      依赖组件已齐全：%s" % "、".join(DEP_PACKAGES))
        return True, []
    log("      正在安装：%s …" % "、".join(missing))
    code, out, err = _run_pip(["install", "--disable-pip-version-check"]
                              + missing)
    if code != 0:
        log("      安装失败，请手动执行：pip install %s" % " ".join(missing))
        tail = (out + err).strip().splitlines()[-6:]
        for line in tail:
            log("      | %s" % line)
        return False, []
    if "pywin32" in missing and not _pywin32_usable():
        script = _postinstall_script()
        if script:
            log("      正在初始化 pywin32 …")
            try:
                subprocess.run([sys.executable, script, "-install"],
                               capture_output=True, timeout=300)
            except Exception:
                pass
    if not all(dep_installed(p) for p in missing):
        log("      安装未完全成功，请检查上面的提示。")
        return False, []
    log("      依赖组件安装完成。")
    return True, missing


def uninstall_deps(packages, log=print):
    """卸载指定的 Python 包；返回 (ok, error)。"""
    if not packages:
        return True, ""
    log("      正在卸载依赖：%s …" % "、".join(packages))
    code, out, err = _run_pip(["uninstall", "-y"] + list(packages), timeout=300)
    if code != 0:
        return False, (out + err).strip()[-300:]
    if "pywin32" in packages:
        _cleanup_pywin32(log)
    log("      依赖组件已卸载。")
    return True, ""


def _cleanup_pywin32(log=print):
    """pip 卸载 pywin32 后可能残留 .pth 与 DLL，一并清掉。"""
    import sysconfig
    dirs = []
    try:
        dirs.append(sysconfig.get_paths()["purelib"])
    except Exception:
        pass
    try:
        dirs.extend(__import__("site").getsitepackages())
    except Exception:
        pass
    for base in dirs:
        if not base or not os.path.isdir(base):
            continue
        pth = os.path.join(base, "pywin32.pth")
        if os.path.isfile(pth):
            try:
                os.remove(pth)
                log("      已清理残留：%s" % os.path.basename(pth))
            except OSError:
                pass
        sys_dir = os.path.join(base, "pywin32_system32")
        if os.path.isdir(sys_dir):
            try:
                shutil.rmtree(sys_dir, ignore_errors=True)
                log("      已清理残留：pywin32_system32")
            except OSError:
                pass
