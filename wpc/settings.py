# -*- coding: utf-8 -*-
"""settings.py —— config.json 读写与区分点设置校验（纯数据逻辑，不依赖 COM）"""
import json
import os

from pdftools import (DOT_INSET_MM_DEFAULT, DOT_INSET_MM_MAX, DOT_INSET_MM_MIN,
                      DOT_SIZE_MM_DEFAULT, DOT_SIZE_MM_MAX, DOT_SIZE_MM_MIN,
                      LANDSCAPE_DIRECTIONS, MARK_CORNERS, MARK_SCHEME_DEFAULT,
                      MARK_SCHEMES)


def _load_config(config_path):
    """读取配置文件（不存在/损坏时返回 {}）。"""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_config(config_path, updates):
    """把若干键合并写回配置文件（不会丢掉其它已有设置）。"""
    data = _load_config(config_path)
    data.update(updates or {})
    try:
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _load_output_dir(config_path):
    """从配置文件读取输出目录；没有则返回 None（用默认下载目录）。"""
    d = _load_config(config_path).get("output_dir")
    if d and os.path.isdir(d):
        return d
    return None


def _save_output_dir(config_path, output_dir):
    _save_config(config_path, {"output_dir": output_dir})


# ---- 系统“选择输出文件夹”对话框标题（随界面语言变化）----
FOLDER_DIALOG_TITLES = {
    "zh-CN": "选择输出文件夹",
    "zh-TW": "選擇輸出資料夾",
    "en": "Choose output folder",
    "ja": "出力フォルダーを選択",
    "ko": "출력 폴더 선택",
    "es": "Elegir carpeta de salida",
    "ru": "Выберите папку вывода",
}


# ---- 区分点设置的默认值与校验（持久化到 config.json 的 marks 键）----
DEFAULT_MARKS = {
    "scheme": MARK_SCHEME_DEFAULT,
    "corner": "bl",
    "size_mm": DOT_SIZE_MM_DEFAULT,
    "inset_mm": DOT_INSET_MM_DEFAULT,
    "landscape": "ccw",
}


def _normalize_marks(data):
    """把任意输入整理成合法的区分点设置（越界/非法值回退默认）。"""
    data = data if isinstance(data, dict) else {}
    corner = str(data.get("corner") or DEFAULT_MARKS["corner"])
    if corner not in MARK_CORNERS:
        corner = DEFAULT_MARKS["corner"]
    scheme = str(data.get("scheme") or DEFAULT_MARKS["scheme"])
    if scheme not in MARK_SCHEMES:
        scheme = DEFAULT_MARKS["scheme"]
    landscape = str(data.get("landscape") or DEFAULT_MARKS["landscape"])
    if landscape not in LANDSCAPE_DIRECTIONS:
        landscape = DEFAULT_MARKS["landscape"]
    try:
        size_mm = float(data.get("size_mm"))
    except (TypeError, ValueError):
        size_mm = DEFAULT_MARKS["size_mm"]
    size_mm = round(max(DOT_SIZE_MM_MIN, min(DOT_SIZE_MM_MAX, size_mm)), 4)
    try:
        inset_mm = float(data.get("inset_mm"))
    except (TypeError, ValueError):
        inset_mm = DEFAULT_MARKS["inset_mm"]
    inset_mm = round(max(DOT_INSET_MM_MIN, min(DOT_INSET_MM_MAX, inset_mm)), 2)
    return {"scheme": scheme, "corner": corner,
            "size_mm": size_mm, "inset_mm": inset_mm,
            "landscape": landscape}


def _load_marks(config_path):
    return _normalize_marks(_load_config(config_path).get("marks"))
