# -*- coding: utf-8 -*-
"""handler.py —— HTTP 路由层：请求校验（Host/Origin/CSRF）、静态资源与各 API 端点"""
import hmac
import json
import os
import shutil
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler
from urllib.parse import quote, unquote, urlparse

from pdftools import (DOT_INSET_MM_DEFAULT, DOT_INSET_MM_MAX, DOT_INSET_MM_MIN,
                      DOT_SIZE_MM_DEFAULT, DOT_SIZE_MM_MAX, DOT_SIZE_MM_MIN,
                      LANDSCAPE_DIRECTIONS, MARK_CORNERS, MARK_SCHEME_DEFAULT,
                      MARK_SCHEMES, PdfMergeError, copy_pdf, merge_pdfs)

from wpc.constants import ALLOWED_EXTS, MAX_UPLOAD
from wpc.paths import ensure_output_dir
from wpc.settings import FOLDER_DIALOG_TITLES, _normalize_marks
from wpc.uploads import (_KIND_EXT, _KIND_OK_EXTS, _parse_multipart,
                         sniff_kind, unique_path)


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
        ext = os.path.splitext(target)[1].lower()
        ctype = {
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(ext, "application/octet-stream")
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
