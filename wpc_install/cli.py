# -*- coding: utf-8 -*-
"""cli.py —— 命令行入口（install / uninstall / status）"""
import argparse
import sys

from wpc_install.common import APP_NAME
from wpc_install.flow import install, status, uninstall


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
