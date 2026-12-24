# -*- coding: utf-8 -*-
"""本地 Web 服务：文件队列管理 + 转换任务 API。

界面为浏览器（static/index.html），渲染全部在工作线程内
通过本机 Word / WPS 引擎完成（COM 线程绑定，不跨线程使用）。
"""
import hmac
import json
import os
import queue
import re
import shutil
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlparse

from engine import ENGINE_CANDIDATES, WORD_EXTS, EnginePool, WordEngineError
from pdftools import (DOT_INSET_MM_DEFAULT, DOT_INSET_MM_MAX, DOT_INSET_MM_MIN,
                      DOT_SIZE_MM_DEFAULT, DOT_SIZE_MM_MAX, DOT_SIZE_MM_MIN,
                      LANDSCAPE_DIRECTIONS, MARK_CORNERS, MARK_SCHEME_DEFAULT,
                      MARK_SCHEMES, PdfMergeError, copy_pdf, merge_pdfs)

MAX_UPLOAD = 200 * 1024 * 1024  # 200MB
PORT_CANDIDATES = [8790, 8791, 8792, 8793, 8795, 8798]

OUT_ROOT_NAME = "Word PDF转换器_输出"  # 兼容旧版常量，不再使用
CONFIG_NAME = "config.json"

# 上传允许的类型：Word 文档 + PDF
# .odt 不在此列：Word 引擎对它支持不稳定，统一提示用户另存为 .docx
ALLOWED_EXTS = (WORD_EXTS - {".odt"}) | {".pdf"}


_FOLDER_DOWNLOADS = "{374DE290-123F-4565-9164-39C4925E467B}"
_FOLDER_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


def _known_folder(folder_id):
    """读取 Windows 已知文件夹（Shell KnownFolder）的真实路径；失败返回 None。"""
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_byte * 8)]

        raw = uuid.UUID(folder_id).bytes
        guid = _GUID(
            int.from_bytes(raw[0:4], "big"),
            int.from_bytes(raw[4:6], "big"),
            int.from_bytes(raw[6:8], "big"),
            (ctypes.c_byte * 8)(*[b - 256 if b > 127 else b
                                  for b in raw[8:16]]))
        buf = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(guid), 0, 0, ctypes.byref(buf)) == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return None


def _downloads_dir():
    """本机“下载”文件夹（Shell KnownFolder，中文系统的“下载”也能正确识别）。"""
    path = _known_folder(_FOLDER_DOWNLOADS)
    if path:
        return path
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Downloads"), os.path.join(home, "下载")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Downloads")


def _desktop_dir():
    """本机“桌面”文件夹（Shell KnownFolder，中文系统的“桌面”也能识别）。"""
    path = _known_folder(_FOLDER_DESKTOP)
    if path:
        return path
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Desktop"), os.path.join(home, "桌面")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Desktop")


def _norm_path(path):
    return os.path.normcase(os.path.abspath(path))


def on_desktop(path):
    """path 是否就是桌面本身或桌面下的路径。"""
    try:
        desktop = _norm_path(_desktop_dir())
        target = _norm_path(path)
        return (target == desktop or
                os.path.commonpath([target, desktop]) == desktop)
    except Exception:
        return False


def ensure_output_dir(path):
    """确保输出目录存在；但绝不在桌面上自动新建文件夹。

    返回 (ok, error)。已存在的目录不需要创建，直接可用。
    """
    if os.path.isdir(path):
        return True, ""
    if on_desktop(path):
        return False, (
            "为避免在你的桌面上自动创建新文件夹，本工具不会自动新建：\n%s\n"
            "请先在桌面手动创建该文件夹，或改用其他输出目录。" % path)
    try:
        os.makedirs(path, exist_ok=True)
    except Exception as e:
        return False, "目录无法创建：%s\n(%s)" % (path, e)
    if not os.access(path, os.W_OK):
        return False, "目录不可写：%s" % path
    return True, ""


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


# ----------------------------------------------------------------------
# 工作线程：唯一持有引擎实例的 COM 线程
# ----------------------------------------------------------------------
class Worker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.q = queue.Queue()
        self.pool = EnginePool()

    def run(self):
        import pythoncom
        pythoncom.CoInitialize()
        while True:
            item = self.q.get()
            if item is None:
                break
            kind, payload, box, ev = item
            try:
                box["result"] = self._run(kind, payload)
            except Exception as e:
                box["result"] = {"ok": False,
                                 "error": "%s: %s" % (type(e).__name__, e)}
            finally:
                ev.set()
        self.pool.close_all()

    def _run(self, kind, payload):
        if kind == "detect":
            from engine import detect_engines
            return {"ok": True, "engines": detect_engines()}
        if kind == "convert":
            return self._convert(payload)
        raise WordEngineError("未知任务类型: %s" % kind)

    # ------------------------------------------------------------------
    def _convert(self, payload):
        mode = payload.get("mode")            # each_pdf | merge_docx | merge_pdf
        engine_id = payload.get("engine")     # ProgID
        name = (payload.get("name") or "").strip()
        items = payload.get("items") or []    # [{name, path, kind}]
        if not items:
            raise WordEngineError("文件队列为空")

        def _is_pdf(item):
            return item.get("kind") == "pdf"

        progress = payload.get("_progress")   # 回调 fn(done, total, message)
        outputs = []
        # 所有产物先写进本任务的暂存目录（系统临时目录内），
        # 用户点击“下载”后才复制到输出目录
        stage_dir = payload.get("stage_dir") or payload.get("out_dir")
        try:
            os.makedirs(stage_dir, exist_ok=True)
        except Exception as e:
            raise WordEngineError("暂存目录不可用：%s\n(%s)" % (stage_dir, e))
        has_pdf = any(_is_pdf(it) for it in items)
        has_doc = any(not _is_pdf(it) for it in items)
        marks = payload.get("marks") if isinstance(payload.get("marks"), dict) \
            else None

        if mode == "each_pdf":
            # 队列内逐文件处理：Word 用引擎转 PDF，PDF 直接拷贝到暂存目录
            total = len(items)
            used = set()
            for i, item in enumerate(items, 1):
                if _is_pdf(item):
                    out = unique_path(stage_dir,
                                      unique_pdf_name(item["name"], used))
                    copy_pdf(item["path"], out)
                    outputs.append(out)
                else:
                    if not engine_id:
                        raise WordEngineError("未选择渲染引擎")
                    engine = self.pool.get(engine_id)
                    out = unique_path(stage_dir,
                                      unique_pdf_name(item["name"], used))
                    engine.convert_to_pdf(item["path"], out)
                    outputs.append(out)
                if progress:
                    progress(i, total, "已处理 %s" % item["name"])
            return {"ok": True, "outputs": outputs}

        if mode == "merge_docx":
            if has_pdf:
                raise WordEngineError(
                    "合并为 DOCX 仅支持 Word 文档，请移除队列中的 PDF，"
                    "或将输出类型改为 PDF")
            if not engine_id:
                raise WordEngineError("未选择渲染引擎")
            engine = self.pool.get(engine_id)
            first_name = payload.get("first_name") or items[0]["name"]
            out_name = _safe_name(name or os.path.splitext(first_name)[0])
            out = unique_path(stage_dir, out_name + ".docx")
            engine.merge([it["path"] for it in items], out)
            outputs.append(out)
            if progress:
                progress(1, 1, "已生成 %s" % os.path.basename(out))
            return {"ok": True, "outputs": outputs}

        if mode == "merge_pdf":
            first_name = payload.get("first_name") or items[0]["name"]
            out_name = _safe_name(name or os.path.splitext(first_name)[0])
            out = unique_path(stage_dir, out_name + ".pdf")

            if not has_doc:
                # 纯 PDF：pypdf 无损按页合并，不需要引擎
                merge_pdfs(items, out, marks=marks)
                if progress:
                    progress(1, 1, "已合并 %d 个 PDF" % len(items))
                return {"ok": True, "outputs": outputs + [out]}

            # 含 Word 文档：Word 先用引擎逐份渲染成 PDF（保持按页合并逻辑），
            # 再与队列中的 PDF 一起按顺序无损拼接
            if not engine_id:
                raise WordEngineError("未选择渲染引擎")
            engine = self.pool.get(engine_id)
            tmp_dir = tempfile.mkdtemp(prefix="quprint_render_")
            try:
                prepared = []
                total = len(items)
                for i, item in enumerate(items, 1):
                    if _is_pdf(item):
                        prepared.append(item)
                    else:
                        # 加序号前缀：队列里出现同名文档时，临时 PDF 不会互相覆盖
                        tmp_pdf = os.path.join(
                            tmp_dir,
                            "%02d_%s.pdf" % (
                                i, os.path.splitext(item["name"])[0]))
                        engine.convert_to_pdf(item["path"], tmp_pdf)
                        prepared.append({"path": tmp_pdf,
                                         "name": item["name"]})
                    if progress:
                        progress(i, total, "已处理 %s" % item["name"])
                merge_pdfs(prepared, out, marks=marks)
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            outputs.append(out)
            if progress:
                progress(1, 1, "已生成 %s" % os.path.basename(out))
            return {"ok": True, "outputs": outputs}

        raise WordEngineError("未知转换模式: %s" % mode)


# ----------------------------------------------------------------------
# HTTP 服务
# ----------------------------------------------------------------------
class _Handler(BaseHTTPRequestHandler):
    server_version = "QuPrint-WordTool/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    # ------------------------------------------------------------------
    def _write(self, body):
        """写响应体；浏览器中途关掉页面时安静收场，不在控制台刷异常。"""
        try:
            self.wfile.write(body)
        except OSError:            # BrokenPipe / ConnectionAborted 等
            self.close_connection = True

    def _json(self, code, obj):
        self._responded = True
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self._write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return b""
        return self.rfile.read(length)

    # ------------------------------------------------------------------
    def _client_allowed(self):
        """只接受发自本机页面的请求。

        本服务虽然只绑定 127.0.0.1，但任何网站都能让访客的浏览器往这个端口发请求。
        两处校验各挡一类攻击：
          · Host —— 挡 DNS rebinding（恶意域名解析到 127.0.0.1，Host 头是攻击者域名）；
          · Origin —— 挡 CSRF（恶意网页直接 POST 过来，Origin 是攻击者站点）。
        任一项不符即拒绝，避免 /api/install、/api/clear 之类接口被外部页面偷偷调用。
        """
        local = ("127.0.0.1", "localhost", "::1")
        host = (self.headers.get("Host") or "").strip().lower()
        if host:
            hostname = urlparse("//" + host).hostname or ""
            if hostname not in local:
                return False
        origin = (self.headers.get("Origin") or "").strip()
        if origin:
            if origin.lower() == "null":     # file:// 或沙箱 iframe，同样不可信
                return False
            if (urlparse(origin).hostname or "") not in local:
                return False
        return True

    def _token_ok(self):
        """校验写请求携带的会话令牌（X-CSRF-Token 头）。

        令牌在每次启动时重新生成、只出现在页面 HTML 里，因此跨站页面拿不到；
        同机其他本地服务即使绕过 Host/Origin 校验，也过不了这一关。
        """
        sent = (self.headers.get("X-CSRF-Token") or "").strip()
        return bool(sent) and hmac.compare_digest(sent, self.app.csrf_token)

    def do_GET(self):
        if not self._client_allowed():
            return self._json(403, {"ok": False, "error": "拒绝非本机页面的请求"})
        path = urlparse(self.path).path
        if path.startswith("/static/"):
            return self._serve_static(path[len("/static/"):])
        if path == "/" or path == "/index.html":
            return self._serve_index()
        if path == "/api/files":
            return self._json(200, {"ok": True,
                                    "files": self.app.file_list()})
        if path == "/health":
            # app.py 用它判断“工具是否已在运行”；dir 用于判断是不是同一个副本
            return self._json(200, {"ok": True, "app": "Word PDF转换器",
                                    "dir": self.app.app_dir})
        if path == "/api/output":
            return self._json(200, {"ok": True,
                                    "output_dir": self.app.out_dir,
                                    "default_dir": self.app.default_dir})
        if path == "/api/engines":
            return self._engines()
        if path == "/api/marks":
            return self._json(200, {"ok": True,
                                    "marks": self.app.marks_settings()})
        if path == "/api/install/status":
            return self._install_status()
        if path.startswith("/api/task/"):
            tid = path.rsplit("/", 1)[-1]
            task = self.app.tasks.get(tid)
            if not task:
                return self._json(404, {"ok": False, "error": "任务不存在"})
            return self._json(200, {"ok": True, "task": task})
        if path.startswith("/api/download/"):
            return self._download(path)
        return self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if not self._client_allowed():
            self.close_connection = True
            return self._json(403, {"ok": False, "error": "拒绝非本机页面的请求"})
        if not self._token_ok():
            self.close_connection = True
            return self._json(403, {"ok": False, "error": "会话令牌无效，请刷新页面"})
        path = urlparse(self.path).path
        self._responded = False
        if path == "/api/upload":
            return self._upload()
        if path == "/api/reorder":
            return self._reorder()
        if path == "/api/clear":
            self.app.clear_files()
            return self._json(200, {"ok": True})
        if path == "/api/browse-folder":
            return self._browse_folder()
        if path == "/api/set-output":
            return self._set_output()
        if path == "/api/marks":
            return self._save_marks()
        if path == "/api/install":
            return self._install()
        if path == "/api/uninstall":
            return self._uninstall()
        if path == "/api/convert":
            return self._convert()
        if path == "/api/save":
            return self._save()
        if path == "/api/open-output":
            return self._open_output()
        return self._json(404, {"ok": False, "error": "not found"})

    def do_DELETE(self):
        if not self._client_allowed():
            self.close_connection = True
            return self._json(403, {"ok": False, "error": "拒绝非本机页面的请求"})
        if not self._token_ok():
            self.close_connection = True
            return self._json(403, {"ok": False, "error": "会话令牌无效，请刷新页面"})
        path = urlparse(self.path).path
        if path.startswith("/api/files/"):
            fid = path.rsplit("/", 1)[-1]
            ok = self.app.remove_file(fid)
            if ok:
                return self._json(200, {"ok": True})
            return self._json(404, {"ok": False, "error": "文件不存在"})
        return self._json(404, {"ok": False, "error": "not found"})

    # ------------------------------------------------------------------
    def _serve_static(self, rel):
        """只读静态目录内的前端资源（i18n 脚本等），拒绝路径穿越。"""
        base = os.path.abspath(self.app.static_dir)
        target = os.path.abspath(os.path.join(base, rel))
        if not target.startswith(base + os.sep) or not os.path.isfile(target):
            return self._json(404, {"ok": False, "error": "not found"})
        ctype = "application/javascript; charset=utf-8" if target.endswith(".js") else "application/octet-stream"
        try:
            with open(target, "rb") as f:
                body = f.read()
        except OSError:
            return self._json(404, {"ok": False, "error": "not found"})
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self._write(body)

    def _serve_index(self):
        html_path = os.path.join(self.app.static_dir, "index.html")
        try:
            with open(html_path, "rb") as f:
                body = f.read()
        except OSError:
            return self._json(500, {"ok": False, "error": "index.html 缺失"})
        # 注入本次会话的一次性令牌：前端随后把它放进 X-CSRF-Token 头。
        # 页面每次请求都重新渲染，令牌不会写进磁盘，也不会被别的站点读到。
        body = body.replace(b"__CSRF_TOKEN__", self.app.csrf_token.encode("ascii"))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self._write(body)

    def _engines(self):
        cached = self.app.engines_cache
        if cached:
            return self._json(200, {"ok": True, "engines": cached})
        box, ev = {}, threading.Event()
        self.app.worker.q.put(("detect", {}, box, ev))
        if not ev.wait(120):
            return self._json(500, {"ok": False, "error": "引擎探测超时"})
        result = box.get("result") or {}
        if result.get("ok"):
            self.app.engines_cache = result["engines"]
        return self._json(200, result)

    def _upload(self):
        try:
            ctype = self.headers.get("Content-Type") or ""
            # 先按 Content-Length 拦截：否则超大请求会先被整个读进内存再判断，
            # 声称 200MB 上限却拦不住真正的内存耗尽。
            declared = int(self.headers.get("Content-Length") or 0)
            if declared > MAX_UPLOAD + 2 * 1024 * 1024:   # 余量容纳 multipart 头部
                self.close_connection = True
                return self._json(413, {"ok": False, "error": "文件超过 200MB"})
            body = self._read_body()
            if not body:
                return self._json(400, {"ok": False, "error": "文件内容为空"})
            if len(body) > MAX_UPLOAD + 2 * 1024 * 1024:
                self.close_connection = True
                return self._json(413, {"ok": False, "error": "文件超过 200MB"})

            # multipart（浏览器 FormData）与原始字节直传都支持
            mp_name = None
            if ctype.startswith("multipart/"):
                body, mp_name = _parse_multipart(body, ctype)
                if body is None:
                    return self._json(400, {"ok": False,
                                            "error": "上传数据解析失败，请重试"})

            # 解析出真实文件内容后再卡一次上限（此前放行的只是 multipart 头部余量）
            if len(body) > MAX_UPLOAD:
                self.close_connection = True
                return self._json(413, {"ok": False, "error": "文件超过 200MB"})

            # 文件名：X-Filename 请求头优先，其次 multipart 内的 filename
            raw_name = self.headers.get("X-Filename") or mp_name or ""
            name = os.path.basename(unquote(raw_name))
            if not name:
                return self._json(400, {"ok": False, "error": "缺少文件名"})
            orig_ext = os.path.splitext(name)[1].lower()
            if orig_ext not in ALLOWED_EXTS:
                return self._json(400, {"ok": False,
                                        "error": "不支持的文件类型：%s" % orig_ext})

            # 内容嗅探：按真实格式处理，不信任扩展名
            kind = sniff_kind(body)
            if kind == "unknown":
                return self._json(400, {
                    "ok": False,
                    "error": "无法识别 %s 的内容（文件可能下载不完整、"
                             "已损坏或扩展名被修改）" % name})
            inner_ext = _KIND_EXT.get(kind, orig_ext)
            if orig_ext in _KIND_OK_EXTS.get(kind, set()):
                inner_ext = orig_ext  # 扩展名与内容一致，保持原样

            info = self.app.add_file(name, body, inner_ext)
            return self._json(200, {"ok": True, "file": info})
        except Exception as e:
            try:
                return self._json(500, {"ok": False, "error": str(e)})
            except Exception:
                pass

    def _reorder(self):
        try:
            payload = json.loads(self._read_body() or b"{}")
            ids = payload.get("ids") or []
            self.app.reorder_files(ids)
            return self._json(200, {"ok": True,
                                    "files": self.app.file_list()})
        except Exception as e:
            return self._json(400, {"ok": False, "error": str(e)})

    def _convert(self):
        try:
            payload = json.loads(self._read_body() or b"{}")
            mode = payload.get("mode")
            if mode not in ("each_pdf", "merge_docx", "merge_pdf"):
                return self._json(400, {"ok": False, "error": "未知转换模式"})
            flist = self.app.file_list()
            items = self.app.file_items()
            if not items:
                return self._json(400, {"ok": False, "error": "文件队列为空"})
            # 默认输出名取队列第一个文件的原始文件名（去扩展名）
            payload["first_name"] = flist[0]["name"] if flist else ""
            payload["items"] = items
            payload["out_dir"] = self.app.out_dir

            task_id = uuid.uuid4().hex[:12]
            # 每个任务独立的暂存目录：转换产物先落这里，不直接写输出目录
            stage_dir = os.path.join(self.app.stage_dir, task_id)
            try:
                os.makedirs(stage_dir, exist_ok=True)
            except Exception as e:
                return self._json(500, {"ok": False,
                                        "error": "暂存目录不可用：%s" % e})
            payload["stage_dir"] = stage_dir

            task = {"id": task_id, "status": "running", "done": 0,
                    "total": len(items) if mode == "each_pdf" else 1,
                    "message": "排队中…", "outputs": [], "error": ""}
            # 记录区分点设置：前端据此显示图例（仅合并为 PDF 时生效）
            marks = payload.get("marks")
            if mode == "merge_pdf" and isinstance(marks, dict) and marks.get("enabled"):
                task["marks"] = {"enabled": True,
                                 "corner": marks.get("corner") or "bl",
                                 "size_mm": marks.get("size_mm"),
                                 "inset_mm": marks.get("inset_mm"),
                                 "landscape": marks.get("landscape") or "ccw",
                                 "scheme": marks.get("scheme") or "odd1_even0"}
            self.app.tasks[task_id] = task

            def progress(done, total, message):
                task["done"] = done
                task["total"] = total
                task["message"] = message

            payload["_progress"] = progress
            box, ev = {}, threading.Event()
            self.app.worker.q.put(("convert", payload, box, ev))

            # 后台等待任务完成并回填状态，前端轮询 /api/task/<id> 获取进度
            def _finish():
                ev.wait(1800)
                result = box.get("result") or {}
                if result.get("ok"):
                    task["status"] = "done"
                    task["outputs"] = [self.app.stage_info(p) for p in
                                       result.get("outputs", [])]
                    task["done"] = task["total"]
                    task["message"] = "已暂存，等待下载"
                else:
                    task["status"] = "error"
                    task["error"] = result.get("error", "转换失败")

            threading.Thread(target=_finish, daemon=True).start()
            return self._json(200, {"ok": True, "task_id": task_id})
        except Exception as e:
            return self._json(500, {"ok": False, "error": str(e)})

    def _save(self):
        """把暂存的转换结果写入输出目录 —— 只有用户点击“下载”才会调用。"""
        try:
            payload = json.loads(self._read_body() or b"{}")
            tid = str(payload.get("task_id") or "")
            task = self.app.tasks.get(tid)
            if not task:
                return self._json(404, {"ok": False, "error": "任务不存在"})
            if task.get("status") != "done":
                return self._json(400, {"ok": False,
                                        "error": "任务尚未完成，无法下载"})
            outs = task.get("outputs") or []
            if not outs:
                return self._json(400, {"ok": False, "error": "没有可下载的文件"})

            raw_idx = payload.get("indices")
            if raw_idx is None:
                raw_idx = list(range(len(outs))) if payload.get("all") else []
            if not isinstance(raw_idx, list):
                raw_idx = [raw_idx]
            idxs = []
            for i in raw_idx:
                try:
                    n = int(i)
                except (TypeError, ValueError):
                    continue
                if 0 <= n < len(outs) and n not in idxs:
                    idxs.append(n)
            if not idxs:
                return self._json(400, {"ok": False,
                                        "error": "没有可下载的文件"})

            ok, err = ensure_output_dir(self.app.out_dir)
            if not ok:
                return self._json(400, {"ok": False, "error": err})

            saved = []
            for i in idxs:
                item = outs[i]
                dst = item.get("saved_path") or ""
                if not (dst and os.path.isfile(dst)):
                    staged = item.get("staged") or ""
                    if not os.path.isfile(staged):
                        return self._json(404, {
                            "ok": False,
                            "error": "暂存文件已失效，请重新转换：%s"
                                     % item.get("name", "")})
                    dst = unique_path(self.app.out_dir, item["name"])
                    try:
                        shutil.copy2(staged, dst)
                    except Exception as e:
                        return self._json(500, {
                            "ok": False,
                            "error": "写入输出目录失败：%s" % e})
                    item["saved_path"] = dst
                info = self.app.output_info(dst)
                info["index"] = i
                saved.append(info)
            return self._json(200, {"ok": True, "saved": saved,
                                    "output_dir": self.app.out_dir})
        except Exception as e:
            return self._json(500, {"ok": False, "error": str(e)})

    def _download(self, path):
        # /api/download/<task_id>/<index>：读取暂存文件（供测试/直连使用）
        try:
            parts = path.strip("/").split("/")
            tid, idx = parts[2], int(parts[3])
            task = self.app.tasks.get(tid)
            if not task or idx >= len(task.get("outputs", [])):
                return self._json(404, {"ok": False, "error": "文件不存在"})
            item = task["outputs"][idx]
            abs_path = (item.get("saved_path") or
                        item.get("staged") or item.get("path") or "")
            if not os.path.isfile(abs_path):
                return self._json(404, {"ok": False, "error": "文件已被移除"})
            with open(abs_path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            # 响应头只能是 latin-1，中文文件名必须 URL 编码
            self.send_header("X-Filename",
                             quote(os.path.basename(abs_path)))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self._write(body)
        except Exception:
            try:
                return self._json(404, {"ok": False, "error": "下载失败"})
            except Exception:
                pass

    def _open_output(self):
        try:
            if not os.path.isdir(self.app.out_dir):
                return self._json(400, {
                    "ok": False,
                    "error": "输出目录还不存在（还没有下载过文件）：%s"
                             % self.app.out_dir})
            os.startfile(self.app.out_dir)
            return self._json(200, {"ok": True})
        except Exception as e:
            return self._json(500, {"ok": False, "error": str(e)})

    def _browse_folder(self):
        """弹出系统文件夹选择对话框，选中后直接应用为输出目录。"""
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            try:
                init = self.app.out_dir \
                    if os.path.isdir(self.app.out_dir) else None
                ui_lang = self.headers.get("X-UILang") or "zh-CN"
                dialog_title = FOLDER_DIALOG_TITLES.get(
                    ui_lang, FOLDER_DIALOG_TITLES["zh-CN"])
                path = filedialog.askdirectory(
                    parent=root, title=dialog_title, initialdir=init)
            finally:
                root.destroy()
            if not path:
                return self._json(200, {"ok": True, "cancelled": True,
                                        "output_dir": self.app.out_dir})
            ok, err = self.app.set_output_dir(path)
            if not ok:
                return self._json(400, {"ok": False, "error": err})
            return self._json(200, {"ok": True, "output_dir": self.app.out_dir})
        except Exception as e:
            return self._json(500, {
                "ok": False,
                "error": "无法打开文件夹选择对话框：%s\n请手动输入路径" % e})

    def _set_output(self):
        """设置输出目录；path 为空表示恢复默认（下载文件夹）。"""
        try:
            payload = json.loads(self._read_body() or b"{}")
            path = (payload.get("path") or "").strip().strip('"').strip()
            if not path:
                ok, err = self.app.set_output_dir(None)
                if ok:
                    return self._json(200, {"ok": True,
                                            "output_dir": self.app.out_dir})
                return self._json(400, {
                    "ok": False,
                    "error": err or "无法使用默认下载文件夹"})
            path = os.path.abspath(os.path.expanduser(path))
            if os.path.isfile(path):
                return self._json(400, {"ok": False,
                                        "error": "这是一个文件，请选择文件夹"})
            ok, err = ensure_output_dir(path)
            if not ok:
                return self._json(400, {"ok": False, "error": err})
            ok, err = self.app.set_output_dir(path)
            if not ok:
                return self._json(400, {"ok": False, "error": err})
            return self._json(200, {"ok": True, "output_dir": self.app.out_dir})
        except Exception as e:
            return self._json(400, {"ok": False, "error": str(e)})

    def _save_marks(self):
        """保存区分点设置（规则/位置/大小/边距/横向页），下次启动自动恢复。"""
        try:
            payload = json.loads(self._read_body() or b"{}")
            saved = self.app.set_marks_settings(payload)
            return self._json(200, {"ok": True, "marks": saved})
        except Exception as e:
            return self._json(400, {"ok": False, "error": str(e)})

    # ------------------------------------------------------------------
    # 一键安装 / 一键卸载
    # ------------------------------------------------------------------
    def _install_status(self):
        """当前安装状态：依赖、快捷方式、系统登记项。"""
        try:
            import installer
            st = installer.status()
            st["engines"] = self.app.engines_cache or []
            return self._json(200, {"ok": True, "status": st})
        except Exception as e:
            return self._json(500, {"ok": False, "error": str(e)})

    def _install(self):
        """界面里的「一键安装」：建快捷方式 + 登记系统卸载项。

        依赖组件此时必然已经装好（程序正跑着），所以不会重复 pip 安装。
        """
        try:
            import installer
            lines = []

            def _log(text=""):
                lines.append(text)

            result = installer.install(log=_log, with_deps=True,
                                       with_shortcuts=True,
                                       with_registry=True,
                                       with_engine_check=False)
            st = installer.status()
            st["engines"] = self.app.engines_cache or []
            return self._json(200, {"ok": bool(result.get("ok")),
                                    "log": result.get("log") or lines,
                                    "status": st})
        except Exception as e:
            return self._json(500, {"ok": False, "error": str(e)})

    def _uninstall(self):
        """界面里的「一键卸载」：删快捷方式、登记项、配置与缓存。

        不删 Python 依赖，也不删程序文件夹（程序还在运行）；
        要彻底删除请关掉程序后运行「一键卸载.bat」。
        """
        try:
            import installer
            lines = []

            def _log(text=""):
                lines.append(text)

            result = installer.uninstall(log=_log, with_deps=False,
                                         with_all_deps=False,
                                         with_folder=False,
                                         exclude_dirs=[self.app.session_dir])
            st = installer.status()
            return self._json(200, {"ok": bool(result.get("ok")),
                                    "log": result.get("log") or lines,
                                    "status": st})
        except Exception as e:
            return self._json(500, {"ok": False, "error": str(e)})

    @property
    def app(self):
        return self.server.app


# ----------------------------------------------------------------------
class WebApp:
    """输出目录：默认本机“下载”文件夹，可在界面中指定其他路径（持久化到
    config.json）。不再区分子目录，合并与单文件输出都直接放在输出目录下。"""

    def __init__(self, out_root=None, config_path=None):
        here = os.path.dirname(os.path.abspath(__file__))
        self.app_dir = here
        self.static_dir = os.path.join(here, "static")
        self.session_dir = tempfile.mkdtemp(prefix="quprint_")
        # 暂存区：转换产物先放这里（系统临时目录内），
        # 用户点击“下载”后才复制到输出目录（默认下载文件夹）。
        # 放在临时目录，既不会在桌面建文件夹，也不会提前污染下载文件夹。
        self.stage_dir = os.path.join(self.session_dir, "staged")
        os.makedirs(self.stage_dir, exist_ok=True)
        self.default_dir = _downloads_dir()
        self.config_path = config_path or os.path.join(here, CONFIG_NAME)
        if out_root:
            self.out_dir = out_root
        else:
            self.out_dir = _load_output_dir(self.config_path) or self.default_dir
        ok, _err = ensure_output_dir(self.out_dir)
        if not ok:
            # 配置里指向了不存在的桌面文件夹等情况：回退默认目录，
            # 但同样不自动创建（默认下载文件夹正常情况下已存在）
            self.out_dir = self.default_dir
            ensure_output_dir(self.out_dir)

        self._lock = threading.Lock()
        # 一次性会话令牌：每次启动重新生成，注入页面后由前端随写请求回传。
        # Origin/Host 校验挡不住「同机另一个本地服务」或用户自己复制的 curl，
        # 令牌则要求请求方必须真的读到过这个页面，把敏感接口锁在页面之内。
        self.csrf_token = uuid.uuid4().hex
        self.files = []            # [{id, name, path, size}]
        self.tasks = {}
        self.engines_cache = None
        self.marks = _load_marks(self.config_path)   # 上次用过的区分点设置
        self.worker = Worker()
        self.httpd = None
        self.port = None

    # ------------------------------------------------------------------
    def start(self, port=0):
        """启动服务。

        port=0 表示让系统分配随机空闲端口（测试用）；
        其他值表示从该端口开始依次尝试固定端口候选。
        """
        self.worker.start()
        if port:
            self.port = self._bind_fixed(port)
        else:
            self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            self.port = self.httpd.server_address[1]
        self.httpd.daemon_threads = True
        self.httpd.app = self
        threading.Thread(target=self.httpd.serve_forever,
                         kwargs={"poll_interval": 0.3}, daemon=True).start()

    def _bind_fixed(self, first_port):
        """绑定固定端口。

        注意：Windows 上 SO_REUSEADDR 允许多个 socket 重复绑定同一端口，
        会静默“成功”导致两个实例互相抢请求——绑定期间必须关掉它。
        """
        saved = ThreadingHTTPServer.allow_reuse_address
        ThreadingHTTPServer.allow_reuse_address = False
        try:
            for p in [first_port] + PORT_CANDIDATES:
                try:
                    self.httpd = ThreadingHTTPServer(("127.0.0.1", p), _Handler)
                    return p
                except OSError:
                    continue
        finally:
            ThreadingHTTPServer.allow_reuse_address = saved
        raise RuntimeError(
            "本地端口 %s 均被占用（工具可能已在运行）" % first_port)

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        self.worker.q.put(None)
        self.worker.join(timeout=20)
        shutil.rmtree(self.session_dir, ignore_errors=True)

    @property
    def url(self):
        return "http://127.0.0.1:%d/" % self.port

    # ------------------------------------------------------------------
    def add_file(self, name, data, inner_ext=None):
        """加入队列。inner_ext 为按内容嗅探出的真实扩展名（默认按 name）。"""
        with self._lock:
            fid = uuid.uuid4().hex[:8]
            ext = inner_ext or os.path.splitext(name)[1]
            # 内部文件名：id + 显示名主体 + 真实扩展名
            stem = os.path.splitext(name)[0] or "document"
            path = os.path.join(self.session_dir, "%s_%s%s" % (fid, stem, ext))
            with open(path, "wb") as f:
                f.write(data)
            kind = ext.lower().lstrip(".")
            info = {"id": fid, "name": name, "size": len(data),
                    "kind": kind, "path": path}
            self.files.append(info)
            return info

    def remove_file(self, fid):
        with self._lock:
            for i, f in enumerate(self.files):
                if f["id"] == fid:
                    try:
                        os.remove(f["path"])
                    except OSError:
                        pass
                    del self.files[i]
                    return True
            return False

    def reorder_files(self, ids):
        with self._lock:
            by_id = {f["id"]: f for f in self.files}
            new_list = [by_id[i] for i in ids if i in by_id]
            # 未在 ids 中出现的保持原相对顺序追加在尾部
            rest = [f for f in self.files if f["id"] not in set(ids)]
            self.files = new_list + rest

    def clear_files(self):
        with self._lock:
            for f in self.files:
                try:
                    os.remove(f["path"])
                except OSError:
                    pass
            self.files = []

    def set_output_dir(self, path):
        """切换输出目录（None = 恢复默认下载文件夹），持久化到配置文件。

        返回 (ok, error)。不会在桌面上自动新建文件夹。
        """
        target = path or self.default_dir
        ok, err = ensure_output_dir(target)
        if not ok:
            return False, err
        self.out_dir = target
        _save_output_dir(self.config_path, target)
        return True, ""

    def marks_settings(self):
        """当前（上次保存的）区分点设置。"""
        return dict(self.marks)

    def set_marks_settings(self, data):
        """保存区分点设置到配置文件，下次启动自动恢复。"""
        self.marks = _normalize_marks(data)
        _save_config(self.config_path, {"marks": self.marks})
        return dict(self.marks)

    def file_list(self):
        with self._lock:
            return [{"id": f["id"], "name": f["name"], "size": f["size"],
                     "kind": f["kind"]}
                    for f in self.files]

    def file_items(self):
        """内部使用：按队列顺序返回 [{name, path, kind}]（name 为原始文件名）。"""
        with self._lock:
            return [{"name": f["name"], "path": f["path"], "kind": f["kind"]}
                    for f in self.files]

    def stage_info(self, abs_path):
        """暂存产物信息（尚未写入输出目录）。"""
        return {"name": os.path.basename(abs_path),
                "size": os.path.getsize(abs_path),
                "staged": abs_path,       # 暂存位置（系统临时目录内）
                "saved_path": "",         # 点击“下载”后才会有值
                "rel": ""}

    def output_info(self, abs_path):
        """已保存到输出目录的文件信息。"""
        rel = os.path.relpath(abs_path, self.out_dir)
        return {"name": os.path.basename(abs_path),
                "path": abs_path,
                "size": os.path.getsize(abs_path),
                "rel": rel.replace("\\", "/")}
