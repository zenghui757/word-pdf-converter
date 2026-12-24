# -*- coding: utf-8 -*-
"""安装/卸载子包。

  common.py    常量、路径、安装记录、已知文件夹
  shortcuts.py 桌面/开始菜单快捷方式（.lnk）
  registry.py  控制面板「程序和功能」卸载登记项
  deps.py      pip 依赖检查/安装/卸载（pywin32、pypdf）
  engines.py   渲染引擎探测（仅提示用）
  cleanup.py   配置缓存清理、运行检测、延迟自删
  flow.py      install / uninstall / status 主流程
  cli.py       命令行参数解析与入口
"""
