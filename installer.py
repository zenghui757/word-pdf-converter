# -*- coding: utf-8 -*-
"""一键安装 / 一键卸载。

安装做四件事：
  1. 检查 Python 版本与依赖组件（pywin32、pypdf），缺什么就用 pip 装上
  2. 探测本机渲染引擎（Microsoft Word / WPS 文字），只提示不强制
  3. 创建桌面快捷方式 + 开始菜单快捷方式（都指向「启动.bat」）
  4. 在「控制面板 → 程序和功能」登记卸载项，可以直接从系统里卸载

卸载做五件事：
  1. 删除桌面 / 开始菜单快捷方式
  2. 删除「程序和功能」里的卸载登记项
  3. 删除配置与缓存（config.json、__pycache__、临时目录 quprint_*）
  4. 按需卸载当初由本工具装上的 Python 依赖
  5. 按需删除程序文件夹本身

命令行：
  python installer.py install      一键安装
  python installer.py uninstall    一键卸载
  python installer.py status       查看当前安装状态
"""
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
    """程序所在目录。"""
    return os.path.dirname(os.path.abspath(__file__))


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


# ----------------------------------------------------------------------
# 命令行
# ----------------------------------------------------------------------
def _confirm(question, yes=False):
    if yes:
        return True
    try:
        answer = input("%s [y/N]：" % question).strip().strip("\ufeff").lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in ("y", "yes", "是", "确定", "好", "ok")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="%s 一键安装 / 一键卸载" % APP_NAME)
    sub = parser.add_subparsers(dest="cmd")

    p_install = sub.add_parser("install", help="一键安装")
    p_install.add_argument("--no-deps", action="store_true",
                           help="不检查/安装 Python 依赖")
    p_install.add_argument("--no-shortcut", action="store_true",
                           help="不创建快捷方式")
    p_install.add_argument("--no-registry", action="store_true",
                           help="不登记系统卸载项")
    p_install.add_argument("--no-engine-check", action="store_true",
                           help="不探测渲染引擎")
    p_install.add_argument("-y", "--yes", action="store_true",
                           help="跳过确认")

    p_uninstall = sub.add_parser("uninstall", help="一键卸载")
    p_uninstall.add_argument("--keep-deps", action="store_true",
                             help="保留 Python 依赖")
    p_uninstall.add_argument("--keep-folder", action="store_true",
                              help="保留程序文件夹")
    p_uninstall.add_argument("--all-deps", action="store_true",
                              help="卸载全部依赖（不管是不是本工具装的）")
    p_uninstall.add_argument("-y", "--yes", action="store_true",
                             help="跳过确认")

    sub.add_parser("status", help="查看安装状态")

    args = parser.parse_args(argv)
    cmd = args.cmd or "status"

    if cmd == "status":
        st = status()
        print("程序目录：%s" % st["app_dir"])
        print("Python   ：%s" % st["python"])
        print("依赖     ：%s" % "、".join(
            "%s %s" % (k, "✓" if v else "✗") for k, v in st["deps"].items()))
        print("桌面快捷 ：%s" % ("已创建" if st["desktop_shortcut"] else "未创建"))
        print("开始菜单 ：%s" % ("已创建" if st["start_menu_shortcut"]
                                 else "未创建"))
        print("系统登记 ：%s" % ("已登记" if st["registry"] else "未登记"))
        return 0

    if cmd == "install":
        print("=" * 52)
        print("  %s  一键安装" % APP_NAME)
        print("=" * 52)
        result = install(log=print,
                         with_deps=not args.no_deps,
                         with_shortcuts=not args.no_shortcut,
                         with_registry=not args.no_registry,
                         with_engine_check=not args.no_engine_check)
        print()
        return 0 if result["ok"] else 1

    if cmd == "uninstall":
        print("=" * 52)
        print("  %s  一键卸载" % APP_NAME)
        print("=" * 52)
        print("将删除：桌面/开始菜单快捷方式、系统卸载登记项、"
              "配置与缓存、程序文件夹")
        if not _confirm("确认卸载？", yes=args.yes):
            print("已取消。")
            return 0
        result = uninstall(log=print,
                           with_deps=(not args.keep_deps) or args.all_deps,
                           with_all_deps=args.all_deps,
                           with_folder=not args.keep_folder)
        print()
        return 0 if result["ok"] else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
