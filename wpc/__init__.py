# -*- coding: utf-8 -*-
"""Word PDF 转换器后端包。

模块划分：
  paths.py     Windows 已知文件夹、输出目录校验（桌面保护）
  settings.py  config.json 读写、区分点设置校验
  uploads.py   上传内容嗅探、multipart 解析、文件名净化
  worker.py    转换工作线程（唯一持有 Word COM 引擎的线程）
  http.py      HTTP 路由与 WebApp 状态
"""
