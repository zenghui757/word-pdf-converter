# -*- coding: utf-8 -*-
"""uploads.py —— 上传文件嗅探、multipart 解析与输出文件名生成（纯数据逻辑）"""
import os
import re


# ---- 文件内容嗅探（按魔数识别真实格式，不信任扩展名）----
_KIND_EXT = {
    "ooxml": ".docx",   # docx/docm（ZIP 容器）
    "ole2": ".doc",     # 旧版 .doc（OLE 复合文档）
    "rtf": ".rtf",
    "pdf": ".pdf",
    "text": ".txt",
    "html": ".html",
}
_KIND_OK_EXTS = {
    "ooxml": {".docx", ".docm"},
    "ole2": {".doc"},
    "rtf": {".rtf"},
    "pdf": {".pdf"},
    "text": {".txt"},
    "html": {".html", ".htm"},
}


def sniff_kind(data):
    """按文件头魔数识别真实格式；无法识别返回 'unknown'。"""
    head = data[:512]
    if head.startswith(b"PK\x03\x04"):
        return "ooxml"
    if head.startswith(b"\xD0\xCF\x11\xE0"):
        return "ole2"
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"{\\rtf"):
        return "rtf"
    if head.startswith((b"\xEF\xBB\xBF", b"\xFF\xFE", b"\xFE\xFF")):
        return "text"
    stripped = head.lstrip()
    low = head.lower()
    if stripped.startswith(b"<") and (
            b"<html" in low or b"<?xml" in low or b"<!doctype" in low):
        return "html"
    try:
        head.decode("utf-8")
        return "text"
    except UnicodeDecodeError:
        return "unknown"


def _parse_multipart(body, content_type):
    """解析 multipart/form-data，返回 (文件字节, 文件名)。

    解析失败返回 (None, None)。浏览器 FormData 上传走这条路。
    """
    m = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not m:
        return None, None
    boundary = ("--" + m.group(1)).encode("latin-1")
    for part in body.split(boundary):
        if part.startswith(b"\r\n"):
            part = part[2:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        if not part or part == b"--":
            continue
        header_blob, sep, content = part.partition(b"\r\n\r\n")
        if not sep:
            continue
        headers = header_blob.decode("utf-8", "replace")
        fm = re.search(r'filename="([^"]*)"', headers) or \
            re.search(r"filename=([^;\r\n]+)", headers)
        if fm:
            name = fm.group(1).strip().strip('"')
            return content, name
    return None, None


def unique_path(directory, filename):
    """同名文件自动追加 _2、_3……；绝不覆盖已存在的文件。"""
    stem, ext = os.path.splitext(filename)
    candidate = os.path.join(directory, filename)
    n = 2
    while os.path.exists(candidate):
        candidate = os.path.join(directory, "%s_%d%s" % (stem, n, ext))
        n += 1
    return candidate


def unique_pdf_name(src_path, used):
    stem = os.path.splitext(os.path.basename(src_path))[0] or "document"
    name = stem + ".pdf"
    n = 2
    while name.lower() in used:
        name = "%s_%d.pdf" % (stem, n)
        n += 1
    used.add(name.lower())
    return name


def _safe_name(name):
    """输出名称净化：去掉路径分隔符等非法字符。"""
    return (name or "").replace("/", "_").replace("\\", "_").strip() \
        or "合并文档"
