# -*- coding: utf-8 -*-
"""worker.py —— 转换工作线程：唯一持有 Word/WPS COM 引擎实例的线程"""
import os
import queue
import shutil
import tempfile
import threading

from engine import EnginePool, WordEngineError
from pdftools import copy_pdf, merge_pdfs
from wpc.uploads import _safe_name, unique_path, unique_pdf_name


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
