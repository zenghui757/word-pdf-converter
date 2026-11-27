# -*- coding: utf-8 -*-
"""Word PDF转换器（本机引擎）——入口。

功能：
  · Word 转 PDF（队列内每个文件单独转换）
  · 多 Word 合并（可指定输出 DOCX 或 PDF，按页合并，每份文档从新页开始）
  · 本机多引擎探测与手动选择（Microsoft Word / WPS 文字）

转换结果先暂存在临时目录，用户点击界面上的“下载”后才写入输出目录
（默认下载文件夹）；程序不会在桌面上自动新建任何文件夹。

界面为本地浏览器页面；所有渲染由本机引擎完成。
"""
import os
import sys
import time
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def ensure_deps():
    missing = []
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        missing.append("pywin32")
    try:
        import pypdf  # noqa: F401
    except ImportError:
        missing.append("pypdf")
    if not missing:
        return True
    print("[提示] 未检测到组件：%s，尝试自动安装 …" % "、".join(missing))
    import subprocess
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install"] + missing)
    except Exception as e:
        print("[错误] 组件自动安装失败：%s" % e)
        print("        请手动执行：pip install %s" % " ".join(missing))
        return False
    print("[提示] 组件安装完成，请重新启动本工具。")
    return False


def main():
    if not ensure_deps():
        input("按回车退出 …")
        return

    from server import WebApp

    app = WebApp()
    try:
        app.start(port=8790)
    except Exception as e:
        # 端口被占：很可能工具已在运行，尝试打开现有实例
        try:
            import urllib.request
            with urllib.request.urlopen(
                    "http://127.0.0.1:8790/health", timeout=3) as r:
                if r.status == 200:
                    print("工具已在运行，正在为你打开界面 …")
                    webbrowser.open("http://127.0.0.1:8790/")
                    input("按回车退出 …")
                    return
        except Exception:
            pass
        print("[错误] 服务启动失败：%s" % e)
        input("按回车退出 …")
        return

    print("=" * 52)
    print("  Word PDF转换器（本机引擎）")
    print("  界面地址：%s" % app.url)
    print("  下载目录：%s" % app.out_dir)
    print("  转换完成后先暂存，点击界面上的“下载”才写入上面的目录")
    print("  关闭本窗口即退出（上传/暂存文件自动清理）")
    print("=" * 52)

    try:
        webbrowser.open(app.url)
    except Exception:
        pass

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n正在退出 …")
    finally:
        app.stop()
    print("已退出。")


if __name__ == "__main__":
    main()
