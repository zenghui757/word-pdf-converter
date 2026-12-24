# -*- coding: utf-8 -*-
"""app.py —— WebApp：应用状态、文件队列、任务表、输出目录与服务生命周期"""
import os
import shutil
import tempfile
import threading
import uuid
from http.server import ThreadingHTTPServer

from wpc.constants import CONFIG_NAME, PORT_CANDIDATES
from wpc.handler import _Handler
from wpc.paths import _downloads_dir, ensure_output_dir
from wpc.settings import (_load_marks, _load_output_dir, _normalize_marks,
                          _save_config, _save_output_dir)
from wpc.worker import Worker


class WebApp:
    """输出目录：默认本机“下载”文件夹，可在界面中指定其他路径（持久化到
    config.json）。不再区分子目录，合并与单文件输出都直接放在输出目录下。"""

    def __init__(self, out_root=None, config_path=None):
        # 项目根目录（本文件位于 wpc/ 包内，上一级才是程序目录）
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
