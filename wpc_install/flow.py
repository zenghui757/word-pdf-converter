# -*- coding: utf-8 -*-
"""flow.py —— 安装 / 卸载 / 状态查询主流程"""
import os
import shutil
import sys
import time

from wpc_install.cleanup import clean_app_data, is_app_running, schedule_self_delete
from wpc_install.common import (APP_NAME, APP_VERSION, DEP_PACKAGES, LAUNCHER_NAME,
                                MIN_PYTHON, app_dir, data_dir, load_record, record_path,
                                save_record, shortcut_paths)
from wpc_install.deps import dep_installed, install_deps, uninstall_deps
from wpc_install.engines import detect_engines
from wpc_install.registry import (registry_matches_app, remove_uninstall_entry,
                                  write_uninstall_entry)
from wpc_install.shortcuts import (create_shortcut, remove_shortcut,
                                   shortcut_ok)


# ----------------------------------------------------------------------
# 安装 / 卸载 主流程
# ----------------------------------------------------------------------
def install(log=print, with_deps=True, with_shortcuts=True,
            with_registry=True, with_engine_check=True):
    """执行安装；返回结果字典（含日志行与各项状态）。"""
    lines = []

    def _log(text=""):
        lines.append(text)
        log(text)

    info = {"ok": True, "log": lines, "installed": False}
    base = app_dir()
    paths = shortcut_paths()

    _log("[1/4] 程序目录：%s" % base)
    ver = sys.version_info
    if ver < MIN_PYTHON:
        _log("      Python %d.%d.%d 版本偏低，建议 3.10 以上。"
             % ver[:3])
        info["ok"] = False
    else:
        _log("      Python %d.%d.%d  ✓" % ver[:3])

    _log("[2/4] 检查依赖组件 …")
    new_deps = []
    if with_deps:
        ok, new_deps = install_deps(_log)
        if not ok:
            info["ok"] = False
    else:
        missing = [p for p in DEP_PACKAGES if not dep_installed(p)]
        _log("      依赖状态：%s"
             % ("齐全" if not missing else "缺少 " + "、".join(missing)))
        if missing:
            info["ok"] = False

    _log("[3/4] 检查渲染引擎 …")
    engines = []
    if with_engine_check:
        engines = detect_engines()
        if engines:
            for e in engines:
                _log("      已检测到：%s %s" % (e["name"], e["version"]))
        else:
            _log("      未检测到 Microsoft Word / WPS 文字。")
            _log("      仅合并 PDF 不需要引擎；要用 Word 转换请先装好 Word 或 WPS。")
    info["engines"] = engines

    _log("[4/4] 创建快捷方式与系统登记项 …")
    if with_shortcuts:
        launcher = paths["launcher"]
        if not os.path.isfile(launcher):
            _log("      未找到「%s」，快捷方式指向的程序不存在。" % LAUNCHER_NAME)
            info["ok"] = False
        else:
            for key, label in (("desktop", "桌面快捷方式"),
                               ("start_menu", "开始菜单快捷方式")):
                ok, err = create_shortcut(
                    paths[key], launcher, workdir=base,
                    description="%s —— 本机 Word/PDF 转换工具" % APP_NAME)
                if ok:
                    _log("      %s：%s" % (label, paths[key]))
                else:
                    _log("      %s 创建失败：%s" % (label, err))
                    info["ok"] = False
    if with_registry:
        ok, err = write_uninstall_entry()
        if ok:
            _log("      已登记到「控制面板 → 程序和功能」，可从那里卸载。")
        else:
            _log("      系统登记失败：%s" % err)
            info["ok"] = False

    rec = load_record()
    rec.update({
        "app": APP_NAME,
        "version": APP_VERSION,
        "app_dir": base,
        "installed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "shortcuts": {"desktop": paths["desktop"],
                      "start_menu": paths["start_menu"]},
        "registry": bool(with_registry),
    })
    deps_now = rec.get("deps_installed_by_us") or []
    for pkg in new_deps:
        if pkg not in deps_now:
            deps_now.append(pkg)
    rec["deps_installed_by_us"] = deps_now
    save_record(rec)

    info["installed"] = True
    info["status"] = status()
    if info["ok"]:
        _log("")
        _log("安装完成！现在可以直接用「%s」或桌面快捷方式启动。" % APP_NAME)
    else:
        _log("")
        _log("安装过程中有步骤失败，请看上面的提示。")
    return info


def uninstall(log=print, with_deps=False, with_all_deps=False,
              with_folder=True, exclude_dirs=None):
    """执行卸载；返回结果字典。"""
    lines = []

    def _log(text=""):
        lines.append(text)
        log(text)

    info = {"ok": True, "log": lines}
    rec = load_record()
    paths = shortcut_paths()

    _log("[1/4] 删除快捷方式 …")
    for key, label in (("desktop", "桌面快捷方式"),
                       ("start_menu", "开始菜单快捷方式")):
        path = rec.get("shortcuts", {}).get(key) if isinstance(
            rec.get("shortcuts"), dict) else None
        path = path or paths[key]
        if remove_shortcut(path):
            _log("      已删除%s：%s" % (label, path))
        else:
            _log("      %s不存在，跳过。" % label)
    start_dir = os.path.dirname(paths["start_menu"])
    if os.path.isdir(start_dir):
        shutil.rmtree(start_dir, ignore_errors=True)

    _log("[2/4] 删除系统登记项 …")
    ok, err = remove_uninstall_entry()
    _log("      已从「程序和功能」移除。" if ok
         else "      %s" % err)
    if not ok:
        info["ok"] = False

    _log("[3/4] 清理配置与缓存 …")
    clean_app_data(_log, exclude=exclude_dirs)

    _log("[4/4] 处理 Python 依赖 …")
    ours = rec.get("deps_installed_by_us") or []
    targets = []
    if with_all_deps:
        targets = list(DEP_PACKAGES)
    elif with_deps:
        targets = list(ours)
    if targets:
        ok, err = uninstall_deps(targets, _log)
        if not ok:
            _log("      依赖卸载失败：%s" % err)
            info["ok"] = False
    else:
        _log("      保留 Python 依赖（%s），不影响其它程序使用。"
             % "、".join(DEP_PACKAGES))

    if with_folder:
        folder = app_dir()
        if is_app_running():
            _log("")
            _log("提示：工具正在运行，程序文件夹请先关闭窗口后手动删除：")
            _log("      %s" % folder)
        else:
            ok, err = schedule_self_delete(folder)
            _log("")
            if ok:
                _log("程序文件夹将在关闭窗口后自动删除：%s" % folder)
            else:
                _log("请手动删除程序文件夹：%s" % folder)
    else:
        _log("")
        _log("程序文件夹已保留：%s" % app_dir())

    # 安装记录放在程序目录之外，最后清掉
    try:
        if os.path.isfile(record_path()):
            os.remove(record_path())
    except OSError:
        pass

    info["ok"] = info["ok"] and True
    return info


def status():
    """当前安装状态（快捷方式/登记项是否指向当前这份程序）。"""
    paths = shortcut_paths()
    launcher = paths["launcher"]
    desktop_ok = shortcut_ok(paths["desktop"], launcher)
    start_ok = shortcut_ok(paths["start_menu"], launcher)
    reg_ok = registry_matches_app()
    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "app_dir": app_dir(),
        "data_dir": data_dir(),
        "python": "%d.%d.%d" % sys.version_info[:3],
        "desktop_shortcut": desktop_ok,
        "start_menu_shortcut": start_ok,
        "registry": reg_ok,
        "deps": {p: dep_installed(p) for p in DEP_PACKAGES},
        "installed": desktop_ok or start_ok or reg_ok,
    }
