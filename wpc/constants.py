# -*- coding: utf-8 -*-
"""constants.py —— 服务端共享常量（上传上限、端口候选、配置文件名）"""
from engine import WORD_EXTS

MAX_UPLOAD = 200 * 1024 * 1024  # 200MB
PORT_CANDIDATES = [8790, 8791, 8792, 8793, 8795, 8798]

OUT_ROOT_NAME = "Word PDF转换器_输出"  # 兼容旧版常量，不再使用
CONFIG_NAME = "config.json"

# 上传允许的类型：Word 文档 + PDF
# .odt 不在此列：Word 引擎对它支持不稳定，统一提示用户另存为 .docx
ALLOWED_EXTS = (WORD_EXTS - {".odt"}) | {".pdf"}
